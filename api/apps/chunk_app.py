#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import datetime
import json
import re

import xxhash
from quart import request

from api.db.services.dialog_service import meta_filter
from api.db.services.document_service import DocumentService
from api.db.services.knowledgebase_service import KnowledgebaseService
from api.db.services.llm_service import LLMBundle
from api.db.services.search_service import SearchService
from api.db.services.user_service import UserTenantService
from api.common.check_team_permission import check_kb_team_permission
from api.utils.api_utils import get_data_error_result, get_json_result, server_error_response, validate_request, \
    request_json
from rag.app.qa import beAdoc, rmPrefix
from rag.app.tag import label_question
from rag.nlp import rag_tokenizer, search
from rag.prompts.generator import gen_meta_filter, cross_languages, keyword_extraction
from common.string_utils import remove_redundant_spaces
from common.constants import RetCode, LLMType, ParserType, PAGERANK_FLD
from common import settings
from api.apps import login_required, current_user


@manager.route('/list', methods=['POST'])  # noqa: F821
@login_required
@validate_request("doc_id")
async def list_chunk():
    req = await request_json()
    doc_id = req["doc_id"]
    page = int(req.get("page", 1))
    size = int(req.get("size", 30))
    question = req.get("keywords", "")
    try:
        tenant_id = DocumentService.get_tenant_id(req["doc_id"])
        if not tenant_id:
            return get_data_error_result(message="Tenant not found!")
        e, doc = DocumentService.get_by_id(doc_id)
        if not e:
            return get_data_error_result(message="Document not found!")
        if not getattr(current_user, 'is_superuser', False) and not DocumentService.accessible(doc_id, current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
        def _as_int(value):
            if isinstance(value, (list, tuple)) and value:
                value = value[0]
            try:
                return int(value)
            except (TypeError, ValueError):
                return None

        def _as_float(value):
            if isinstance(value, (list, tuple)) and value:
                value = value[0]
            try:
                return float(value)
            except (TypeError, ValueError):
                return None

        def _normalize_positions(positions):
            if not positions:
                return []
            if isinstance(positions, tuple):
                positions = list(positions)
            return [list(pos) if isinstance(pos, tuple) else pos for pos in positions]

        def _chunk_sort_key(item):
            order, field = item
            positions = field.get("position_int") or []
            first_pos = positions[0] if positions and isinstance(positions[0], (list, tuple)) else []

            page_num = _as_int(field.get("page_num_int"))
            top_num = _as_int(field.get("top_int"))
            order_num = _as_int(field.get("chunk_order_int"))
            if order_num is None:
                order_num = _as_int(field.get("_order_id"))
            left_num = _as_int(first_pos[1] if len(first_pos) > 1 else None)
            pos_page_num = _as_int(first_pos[0] if len(first_pos) > 0 else None)
            pos_top_num = _as_int(first_pos[3] if len(first_pos) > 3 else None)
            create_ts = _as_float(field.get("create_timestamp_flt"))

            return (
                order_num if order_num is not None else float("inf"),
                page_num if page_num is not None else (pos_page_num if pos_page_num is not None else float("inf")),
                top_num if top_num is not None else (pos_top_num if pos_top_num is not None else float("inf")),
                left_num if left_num is not None else float("inf"),
                create_ts if create_ts is not None else float("inf"),
                order,
            )

        def _available_matches(field):
            if "available_int" not in req:
                return True
            requested = int(req["available_int"])
            available = _as_int(field.get("available_int"))
            if requested == 0:
                return (available or 0) < 1
            return available is None or available >= 1

        def _to_response_chunk(chunk_id, field, highlighted_text=None):
            positions = _normalize_positions(field.get("position_int", []))
            available = _as_int(field.get("available_int"))
            d = {
                "chunk_id": chunk_id,
                "content_with_weight": highlighted_text if highlighted_text is not None else field.get("content_with_weight", ""),
                "doc_id": field["doc_id"],
                "docnm_kwd": field["docnm_kwd"],
                "important_kwd": field.get("important_kwd", []),
                "question_kwd": field.get("question_kwd", []),
                "image_id": field.get("img_id", ""),
                "available_int": available if available is not None else 1,
                "positions": positions,
            }
            assert isinstance(d["positions"], list)
            assert len(d["positions"]) == 0 or (isinstance(d["positions"][0], list) and len(d["positions"][0]) == 5)
            return d

        kb_ids = KnowledgebaseService.get_kb_ids(tenant_id)
        res = {"total": 0, "chunks": [], "doc": doc.to_dict()}

        if not question:
            order_field = "_order_id" if settings.docStoreConn.dbType() == "oceanbase" else "chunk_order_int"
            fields = [
                "docnm_kwd", "content_with_weight", "img_id", "important_kwd", "question_kwd",
                "position_int", "doc_id", "page_num_int", "top_int", "create_timestamp_flt",
                "available_int", order_field,
            ]
            total_query = {"doc_ids": [doc_id], "page": 1, "size": 1, "question": "", "sort": False}
            if "available_int" in req:
                total_query["available_int"] = int(req["available_int"])
            total_res = settings.retriever.search(total_query, search.index_name(tenant_id), kb_ids, highlight=[])
            fetch_count = max(int(total_res.total or 0), int(getattr(doc, "chunk_num", 0) or 0), page * size)
            chunks = settings.retriever.chunk_list(
                doc_id,
                tenant_id,
                kb_ids,
                max_count=fetch_count,
                fields=fields,
                sort_by_position=True,
            )
            chunks = [chunk for chunk in chunks if _available_matches(chunk)]
            chunks = [chunk for _, chunk in sorted(enumerate(chunks), key=_chunk_sort_key)]
            res["total"] = len(chunks)
            for chunk in chunks[(page - 1) * size: page * size]:
                res["chunks"].append(_to_response_chunk(chunk["id"], chunk))
            return get_json_result(data=res)

        query = {
            "doc_ids": [doc_id], "page": page, "size": size, "question": question, "sort": True
        }
        if "available_int" in req:
            query["available_int"] = int(req["available_int"])
        sres = settings.retriever.search(query, search.index_name(tenant_id), kb_ids, highlight=["content_ltks"])
        ids = [chunk_id for _, chunk_id in sorted(
            enumerate(sres.ids),
            key=lambda item: _chunk_sort_key((item[0], sres.field.get(item[1], {}))),
        )]

        res["total"] = sres.total
        for id in ids:
            highlighted = remove_redundant_spaces(sres.highlight[id]) if id in sres.highlight else None
            res["chunks"].append(_to_response_chunk(id, sres.field[id], highlighted))
        return get_json_result(data=res)
    except Exception as e:
        if str(e).find("not_found") > 0:
            return get_json_result(data=False, message='No chunk found!',
                                   code=RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/get', methods=['GET'])  # noqa: F821
@login_required
def get():
    chunk_id = request.args["chunk_id"]
    try:
        chunk = None
        tenants = UserTenantService.query(user_id=current_user.id)
        if not tenants:
            return get_data_error_result(message="Tenant not found!")
        for tenant in tenants:
            kb_ids = KnowledgebaseService.get_kb_ids(tenant.tenant_id)
            chunk = settings.docStoreConn.get(chunk_id, search.index_name(tenant.tenant_id), kb_ids)
            if chunk:
                break
        if chunk is None:
            return server_error_response(Exception("Chunk not found"))

        k = []
        for n in chunk.keys():
            if re.search(r"(_vec$|_sm_|_tks|_ltks)", n):
                k.append(n)
        for n in k:
            del chunk[n]

        return get_json_result(data=chunk)
    except Exception as e:
        if str(e).find("NotFoundError") >= 0:
            return get_json_result(data=False, message='Chunk not found!',
                                   code=RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/set', methods=['POST'])  # noqa: F821
@login_required
@validate_request("doc_id", "chunk_id", "content_with_weight")
async def set():
    req = await request_json()
    d = {
        "id": req["chunk_id"],
        "content_with_weight": req["content_with_weight"]}
    d["content_ltks"] = rag_tokenizer.tokenize(req["content_with_weight"])
    d["content_sm_ltks"] = rag_tokenizer.fine_grained_tokenize(d["content_ltks"])
    if "important_kwd" in req:
        if not isinstance(req["important_kwd"], list):
            return get_data_error_result(message="`important_kwd` should be a list")
        d["important_kwd"] = [str(kwd).strip() for kwd in req["important_kwd"] if str(kwd).strip()]
        d["important_tks"] = rag_tokenizer.tokenize(" ".join(d["important_kwd"]))
    if "question_kwd" in req:
        if not isinstance(req["question_kwd"], list):
            return get_data_error_result(message="`question_kwd` should be a list")
        d["question_kwd"] = [str(q).strip() for q in req["question_kwd"] if str(q).strip()]
        d["question_tks"] = rag_tokenizer.tokenize("\n".join(d["question_kwd"]))
    if "tag_kwd" in req:
        d["tag_kwd"] = req["tag_kwd"]
    if "tag_feas" in req:
        d["tag_feas"] = req["tag_feas"]
    if "available_int" in req:
        d["available_int"] = req["available_int"]

    try:
        tenant_id = DocumentService.get_tenant_id(req["doc_id"])
        if not tenant_id:
            return get_data_error_result(message="Tenant not found!")

        embd_id = DocumentService.get_embd_id(req["doc_id"])
        embd_mdl = LLMBundle(tenant_id, LLMType.EMBEDDING, embd_id)

        e, doc = DocumentService.get_by_id(req["doc_id"])
        if not e:
            return get_data_error_result(message="Document not found!")
        if not getattr(current_user, 'is_superuser', False) and not DocumentService.accessible4deletion(req["doc_id"], current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)

        if doc.parser_id == ParserType.QA:
            arr = [
                t for t in re.split(
                    r"[\n\t]",
                    req["content_with_weight"]) if len(t) > 1]
            q, a = rmPrefix(arr[0]), rmPrefix("\n".join(arr[1:]))
            d = beAdoc(d, q, a, not any(
                [rag_tokenizer.is_chinese(t) for t in q + a]))

        embed_questions = d.get("question_kwd")
        if embed_questions is None:
            old_chunk = settings.docStoreConn.get(req["chunk_id"], search.index_name(tenant_id), [doc.kb_id])
            embed_questions = (old_chunk.get("question_kwd") or []) if old_chunk else []
        if isinstance(embed_questions, str):
            embed_questions = [q.strip() for q in embed_questions.split("\n") if q.strip()]
        else:
            embed_questions = [str(q).strip() for q in embed_questions if str(q).strip()]
        embed_text = "\n".join(embed_questions) if embed_questions else d["content_with_weight"]
        v, c = embd_mdl.encode([doc.name, embed_text])
        v = 0.1 * v[0] + 0.9 * v[1]
        d["q_%d_vec" % len(v)] = v.tolist()
        settings.docStoreConn.update({"id": req["chunk_id"]}, d, search.index_name(tenant_id), doc.kb_id)
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route('/switch', methods=['POST'])  # noqa: F821
@login_required
@validate_request("chunk_ids", "available_int", "doc_id")
async def switch():
    req = await request_json()
    try:
        e, doc = DocumentService.get_by_id(req["doc_id"])
        if not e:
            return get_data_error_result(message="Document not found!")
        if not getattr(current_user, 'is_superuser', False) and not DocumentService.accessible4deletion(req["doc_id"], current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
        for cid in req["chunk_ids"]:
            if not settings.docStoreConn.update({"id": cid},
                                                {"available_int": int(req["available_int"])},
                                                search.index_name(DocumentService.get_tenant_id(req["doc_id"])),
                                                doc.kb_id):
                return get_data_error_result(message="Index updating failure")
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route('/rm', methods=['POST'])  # noqa: F821
@login_required
@validate_request("chunk_ids", "doc_id")
async def rm():
    req = await request_json()
    try:
        e, doc = DocumentService.get_by_id(req["doc_id"])
        if not e:
            return get_data_error_result(message="Document not found!")
        if not getattr(current_user, 'is_superuser', False) and not DocumentService.accessible4deletion(req["doc_id"], current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
        if not settings.docStoreConn.delete({"id": req["chunk_ids"]},
                                            search.index_name(DocumentService.get_tenant_id(req["doc_id"])),
                                            doc.kb_id):
            return get_data_error_result(message="Chunk deleting failure")
        deleted_chunk_ids = req["chunk_ids"]
        chunk_number = len(deleted_chunk_ids)
        DocumentService.decrement_chunk_num(doc.id, doc.kb_id, 1, chunk_number, 0)
        for cid in deleted_chunk_ids:
            if settings.STORAGE_IMPL.obj_exist(doc.kb_id, cid):
                settings.STORAGE_IMPL.rm(doc.kb_id, cid)
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route('/create', methods=['POST'])  # noqa: F821
@login_required
@validate_request("doc_id", "content_with_weight")
async def create():
    req = await request_json()
    chunck_id = xxhash.xxh64((req["content_with_weight"] + req["doc_id"]).encode("utf-8")).hexdigest()
    d = {"id": chunck_id, "content_ltks": rag_tokenizer.tokenize(req["content_with_weight"]),
         "content_with_weight": req["content_with_weight"]}
    d["content_sm_ltks"] = rag_tokenizer.fine_grained_tokenize(d["content_ltks"])
    d["important_kwd"] = req.get("important_kwd", [])
    if not isinstance(d["important_kwd"], list):
        return get_data_error_result(message="`important_kwd` is required to be a list")
    d["important_kwd"] = [str(kwd).strip() for kwd in d["important_kwd"] if str(kwd).strip()]
    d["important_tks"] = rag_tokenizer.tokenize(" ".join(d["important_kwd"]))
    d["question_kwd"] = req.get("question_kwd", [])
    if not isinstance(d["question_kwd"], list):
        return get_data_error_result(message="`question_kwd` is required to be a list")
    d["question_kwd"] = [str(q).strip() for q in d["question_kwd"] if str(q).strip()]
    d["question_tks"] = rag_tokenizer.tokenize("\n".join(d["question_kwd"]))
    d["create_time"] = str(datetime.datetime.now()).replace("T", " ")[:19]
    d["create_timestamp_flt"] = datetime.datetime.now().timestamp()
    if "tag_feas" in req:
        d["tag_feas"] = req["tag_feas"]
    if "tag_feas" in req:
        d["tag_feas"] = req["tag_feas"]

    try:
        e, doc = DocumentService.get_by_id(req["doc_id"])
        if not e:
            return get_data_error_result(message="Document not found!")
        if not getattr(current_user, 'is_superuser', False) and not DocumentService.accessible4deletion(req["doc_id"], current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
        d["kb_id"] = [doc.kb_id]
        d["docnm_kwd"] = doc.name
        d["title_tks"] = rag_tokenizer.tokenize(doc.name)
        d["title_sm_tks"] = rag_tokenizer.fine_grained_tokenize(d["title_tks"])
        d["doc_id"] = doc.id

        tenant_id = DocumentService.get_tenant_id(req["doc_id"])
        if not tenant_id:
            return get_data_error_result(message="Tenant not found!")

        e, kb = KnowledgebaseService.get_by_id(doc.kb_id)
        if not e:
            return get_data_error_result(message="Knowledgebase not found!")
        if kb.pagerank:
            d[PAGERANK_FLD] = kb.pagerank

        embd_id = DocumentService.get_embd_id(req["doc_id"])
        embd_mdl = LLMBundle(tenant_id, LLMType.EMBEDDING.value, embd_id)

        v, c = embd_mdl.encode([doc.name, req["content_with_weight"] if not d["question_kwd"] else "\n".join(d["question_kwd"])])
        v = 0.1 * v[0] + 0.9 * v[1]
        d["q_%d_vec" % len(v)] = v.tolist()
        settings.docStoreConn.insert([d], search.index_name(tenant_id), doc.kb_id)

        DocumentService.increment_chunk_num(
            doc.id, doc.kb_id, c, 1, 0)
        return get_json_result(data={"chunk_id": chunck_id})
    except Exception as e:
        return server_error_response(e)


@manager.route('/retrieval_test', methods=['POST'])  # noqa: F821
@login_required
@validate_request("kb_id", "question")
async def retrieval_test():
    req = await request_json()
    page = int(req.get("page", 1))
    size = int(req.get("top_n", req.get("size", 30)))
    question = req["question"]
    kb_ids = req["kb_id"]
    if isinstance(kb_ids, str):
        kb_ids = [kb_ids]
    if not kb_ids:
        return get_json_result(data=False, message='Please specify dataset firstly.',
                               code=RetCode.DATA_ERROR)

    doc_ids = req.get("doc_ids", [])
    use_kg = req.get("use_kg", False)
    top = int(req.get("top_k", 1024))
    langs = req.get("cross_languages", [])
    tenant_ids = []

    if req.get("search_id", ""):
        search_config = SearchService.get_detail(req.get("search_id", "")).get("search_config", {})
        meta_data_filter = search_config.get("meta_data_filter", {})
        metas = DocumentService.get_meta_by_kbs(kb_ids)
        if meta_data_filter.get("method") == "auto":
            chat_mdl = LLMBundle(current_user.id, LLMType.CHAT, llm_name=search_config.get("chat_id", ""))
            filters: dict = gen_meta_filter(chat_mdl, metas, question)
            doc_ids.extend(meta_filter(metas, filters["conditions"], filters.get("logic", "and")))
            if not doc_ids:
                doc_ids = None
        elif meta_data_filter.get("method") == "manual":
            doc_ids.extend(meta_filter(metas, meta_data_filter["manual"], meta_data_filter.get("logic", "and")))
            if meta_data_filter["manual"] and not doc_ids:
                doc_ids = ["-999"]

    try:
        for kb_id in kb_ids:
            e, kb = KnowledgebaseService.get_by_id(kb_id)
            if not e:
                return get_data_error_result(message="Knowledgebase not found!")
            if not getattr(current_user, 'is_superuser', False) and not check_kb_team_permission(kb, current_user.id):
                return get_json_result(
                    data=False, message='No authorization.',
                    code=RetCode.OPERATING_ERROR)
            tenant_ids.append(kb.tenant_id)
        e, kb = KnowledgebaseService.get_by_id(kb_ids[0])
        if not e:
            return get_data_error_result(message="Knowledgebase not found!")

        if langs:
            question = cross_languages(kb.tenant_id, None, question, langs)

        embd_mdl = LLMBundle(kb.tenant_id, LLMType.EMBEDDING.value, llm_name=kb.embd_id)

        rerank_mdl = None
        if req.get("rerank_id"):
            rerank_mdl = LLMBundle(kb.tenant_id, LLMType.RERANK.value, llm_name=req["rerank_id"])

        if req.get("keyword", False):
            chat_mdl = LLMBundle(kb.tenant_id, LLMType.CHAT)
            question += keyword_extraction(chat_mdl, question)

        labels = label_question(question, [kb])
        ranks = settings.retriever.retrieval(question, embd_mdl, tenant_ids, kb_ids, page, size,
                               float(req.get("similarity_threshold", 0.0)),
                               float(req.get("vector_similarity_weight", 0.3)),
                               top,
                               doc_ids, rerank_mdl=rerank_mdl,
                                             highlight=req.get("highlight", False),
                               rank_feature=labels
                               )
        if use_kg:
            ck = settings.kg_retriever.retrieval(question,
                                                   tenant_ids,
                                                   kb_ids,
                                                   embd_mdl,
                                                   LLMBundle(kb.tenant_id, LLMType.CHAT))
            if ck["content_with_weight"]:
                ranks["chunks"].insert(0, ck)
                ranks["chunks"] = ranks["chunks"][:size]

        for c in ranks["chunks"]:
            c.pop("vector", None)
        ranks["labels"] = labels
        ranks["used_rerank"] = bool(rerank_mdl)
        ranks["top_k"] = top
        ranks["top_n"] = size

        return get_json_result(data=ranks)
    except Exception as e:
        if str(e).find("not_found") > 0:
            return get_json_result(data=False, message='No chunk found! Check the chunk status please!',
                                   code=RetCode.DATA_ERROR)
        return server_error_response(e)


@manager.route('/knowledge_graph', methods=['GET'])  # noqa: F821
@login_required
def knowledge_graph():
    doc_id = request.args["doc_id"]
    if not getattr(current_user, 'is_superuser', False) and not DocumentService.accessible4deletion(doc_id, current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
    tenant_id = DocumentService.get_tenant_id(doc_id)
    kb_ids = KnowledgebaseService.get_kb_ids(tenant_id)
    req = {
        "doc_ids": [doc_id],
        "knowledge_graph_kwd": ["graph", "mind_map"]
    }
    sres = settings.retriever.search(req, search.index_name(tenant_id), kb_ids)
    obj = {"graph": {}, "mind_map": {}}
    for id in sres.ids[:2]:
        ty = sres.field[id]["knowledge_graph_kwd"]
        try:
            content_json = json.loads(sres.field[id]["content_with_weight"])
        except Exception:
            continue

        if ty == 'mind_map':
            node_dict = {}

            def repeat_deal(content_json, node_dict):
                if 'id' in content_json:
                    if content_json['id'] in node_dict:
                        node_name = content_json['id']
                        content_json['id'] += f"({node_dict[content_json['id']]})"
                        node_dict[node_name] += 1
                    else:
                        node_dict[content_json['id']] = 1
                if 'children' in content_json and content_json['children']:
                    for item in content_json['children']:
                        repeat_deal(item, node_dict)

            repeat_deal(content_json, node_dict)

        obj[ty] = content_json

    return get_json_result(data=obj)
