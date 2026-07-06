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
import re

from quart import request
from api.db.services import duplicate_name
from api.db.services.dialog_service import (
    DEFAULT_SYSTEM_PROMPT_NO_KNOWLEDGE,
    DEFAULT_SYSTEM_PROMPT_WITH_KNOWLEDGE,
    DialogService,
    KNOWLEDGE_PROMPT_BLOCK,
    get_kb_embedding_model_ids,
    repair_dialog_knowledge_binding,
    resolve_model_runtime_tenant,
)
from common.constants import LLMType, StatusEnum
from api.db.services.tenant_llm_service import TenantLLMService
from api.db.services.knowledgebase_service import KnowledgebaseService
from api.db.services.user_service import TenantService, UserTenantService
from api.common.check_team_permission import check_kb_team_permission
from api.utils.api_utils import server_error_response, get_data_error_result, validate_request
from common.misc_utils import get_uuid
from common.constants import RetCode
from api.utils.api_utils import get_json_result
from api.apps import login_required, current_user

def strip_reasoning_directive(prompt_text: str) -> str:
    return re.sub(r"(?:\n\s*)?//no_thinking\s*", "", prompt_text or "").strip()


def ensure_knowledge_prompt(prompt_text: str) -> str:
    prompt_text = strip_reasoning_directive(prompt_text)
    if not prompt_text:
        return DEFAULT_SYSTEM_PROMPT_WITH_KNOWLEDGE
    if "{knowledge}" in prompt_text:
        return prompt_text
    separator = "\n\n" if not prompt_text.endswith("\n") else "\n"
    return f"{prompt_text}{separator}{KNOWLEDGE_PROMPT_BLOCK}"


def strip_knowledge_prompt(prompt_text: str) -> str:
    prompt_text = strip_reasoning_directive(prompt_text)
    prompt_text = prompt_text.replace(KNOWLEDGE_PROMPT_BLOCK, "")
    prompt_text = prompt_text.replace("{knowledge}", "")
    default_knowledge_intro = DEFAULT_SYSTEM_PROMPT_WITH_KNOWLEDGE.replace(KNOWLEDGE_PROMPT_BLOCK, "").strip()
    if default_knowledge_intro:
        prompt_text = prompt_text.replace(default_knowledge_intro, "")
    prompt_text = prompt_text.replace(
        "你是一个智能助手，请根据知识库的内容回答问题。如果知识库中没有相关信息，请明确告知用户。",
        "",
    )
    prompt_text = re.sub(r"\n{3,}", "\n\n", prompt_text).strip()
    return prompt_text or DEFAULT_SYSTEM_PROMPT_NO_KNOWLEDGE


def apply_reasoning_directive(
    prompt_text: str,
    reasoning_enabled: bool,
    include_knowledge_prompt: bool,
) -> str:
    return (
        ensure_knowledge_prompt(prompt_text)
        if include_knowledge_prompt
        else strip_knowledge_prompt(prompt_text)
    )


def resolve_reasoning_enabled(prompt_config: dict | None) -> bool:
    prompt_config = prompt_config or {}
    return bool(prompt_config.get("reasoning", False))


def resolve_default_model_id(tenant, model_type: str) -> str:
    tenant_field = {
        LLMType.CHAT.value: "llm_id",
        LLMType.EMBEDDING.value: "embd_id",
        LLMType.RERANK.value: "rerank_id",
    }.get(model_type)
    model_id = getattr(tenant, tenant_field, "") if tenant_field else ""
    if model_id and TenantLLMService.get_api_key(current_user.id, model_id):
        return model_id
    return TenantLLMService.get_first_available_model_id(
        current_user.id,
        model_type,
    )


def resolve_default_rerank_id(tenant) -> str:
    return resolve_default_model_id(tenant, LLMType.RERANK.value) or ""


def normalize_requested_rerank_id(rerank_id: str) -> tuple[str, str | None]:
    rerank_id = (rerank_id or "").strip()
    if not rerank_id:
        return "", None
    selected_type = TenantLLMService.llm_id2llm_type(rerank_id)
    if selected_type != LLMType.RERANK.value:
        return "", f"Model({rerank_id}) is not a rerank model"
    if not TenantLLMService.get_api_key(current_user.id, rerank_id):
        return "", f"Rerank model({rerank_id}) not authorized or unavailable"
    return rerank_id, None


@manager.route('/set', methods=['POST'])  # noqa: F821
@login_required
async def set_dialog():
    req = await request.json
    dialog_id = req.get("dialog_id", "")
    is_create = not dialog_id
    name = req.get("name", "New Dialog")
    if not isinstance(name, str):
        return get_data_error_result(message="Dialog name must be string.")
    if name.strip() == "":
        return get_data_error_result(message="Dialog name can't be empty.")
    if len(name.encode("utf-8")) > 255:
        return get_data_error_result(message=f"Dialog name length is {len(name)} which is larger than 255")

    if is_create and DialogService.query(tenant_id=current_user.id, name=name.strip()):
        name = name.strip()
        name = duplicate_name(
            DialogService.query,
            name=name,
            tenant_id=current_user.id,
            status=StatusEnum.VALID.value)

    description = req.get("description", "A helpful dialog")
    icon = req.get("icon", "")
    top_n = req.get("top_n", 5)
    top_k = req.get("top_k", 20)
    requested_embd_id = req.get("embd_id", "")
    rerank_id = req.get("rerank_id", "")
    similarity_threshold = req.get("similarity_threshold", 0.2)
    vector_similarity_weight = req.get("vector_similarity_weight", 0.3)
    llm_setting = req.get("llm_setting", {})
    meta_data_filter = req.get("meta_data_filter", {})
    prompt_config = req.get("prompt_config") or {}
    kb_ids = req.get("kb_ids", []) or []
    prompt_config.pop("refine_multiturn", None)
    prompt_config["quote"] = True
    prompt_config.setdefault("keyword", True)
    prompt_config.setdefault("query_optimization", True)
    prompt_config.setdefault("multi_query", False)
    prompt_config.setdefault("chunk_expansion", False)
    prompt_config.setdefault("use_kg", False)
    prompt_config["tts"] = False
    prompt_config.pop("toc_enhance", None)
    prompt_config["parameters"] = (
        [{"key": "knowledge", "optional": False}] if kb_ids else []
    )
    prompt_config["reasoning"] = resolve_reasoning_enabled(prompt_config)
    # Empty retrieval should fall through to the model's own capability instead
    # of returning a configured canned empty response.
    prompt_config["empty_response"] = ""

    system_prompt = apply_reasoning_directive(
        prompt_config.get("system", ""),
        prompt_config["reasoning"],
        bool(kb_ids),
    )
    prompt_config["system"] = system_prompt

    if not is_create:

        for p in prompt_config.get("parameters", []):
            if p.get("optional"):
                continue
            if system_prompt.find("{%s}" % p["key"]) < 0:
                return get_data_error_result(
                    message="Parameter '{}' is not used".format(p["key"]))

    try:
        e, tenant = TenantService.get_by_id(current_user.id)
        if not e:
            return get_data_error_result(message="Tenant not found!")
        kbs = KnowledgebaseService.get_by_ids(kb_ids)
        if len(kbs) != len(kb_ids):
            return get_data_error_result(message="Knowledge base not found!")
        for kb in kbs:
            if not check_kb_team_permission(kb, current_user.id):
                return get_json_result(
                    data=False,
                    message='No authorization.',
                    code=RetCode.AUTHENTICATION_ERROR)
        try:
            embedding_ids = get_kb_embedding_model_ids(kbs)
        except Exception as exc:
            return get_data_error_result(message=str(exc))
        if requested_embd_id:
            selected_type = TenantLLMService.llm_id2llm_type(requested_embd_id)
            if selected_type != LLMType.EMBEDDING.value:
                return get_data_error_result(message=f"Model({requested_embd_id}) is not an embedding model")
            if not TenantLLMService.get_api_key(current_user.id, requested_embd_id):
                return get_data_error_result(message=f"Embedding model({requested_embd_id}) not authorized")
        if embedding_ids and requested_embd_id and requested_embd_id != embedding_ids[0]:
            return get_data_error_result(
                message=(
                    "The selected embedding model does not match the embedding model used by the selected knowledge bases. "
                    f"Current knowledge base index expects: {embedding_ids[0]}. "
                    "Using a different embedding model will cause query vector dimension/index mismatch and cannot be used for question answering."
                )
            )
        if embedding_ids:
            runtime_tenant_id, runtime_model_id = resolve_model_runtime_tenant(
                embedding_ids,
                [current_user.id] + [kb.tenant_id for kb in kbs],
            )
            if not runtime_tenant_id or not runtime_model_id:
                return get_data_error_result(
                    message=f"Embedding model({embedding_ids[0]}) is unavailable for the current assistant and shared datasets."
                )
        embd_id = requested_embd_id or (embedding_ids[0] if embedding_ids else "")
        if not embd_id or not TenantLLMService.get_api_key(current_user.id, embd_id):
            embd_id = resolve_default_model_id(tenant, LLMType.EMBEDDING.value)
        if not embd_id:
            return get_data_error_result(message="No available embedding model. Please ask an administrator to distribute one.")

        requested_llm_id = req.get("llm_id")
        llm_id = requested_llm_id or resolve_default_model_id(tenant, LLMType.CHAT.value)
        if requested_llm_id:
            selected_type = TenantLLMService.llm_id2llm_type(requested_llm_id)
            if selected_type not in {LLMType.CHAT.value, LLMType.IMAGE2TEXT.value}:
                return get_data_error_result(message=f"Model({requested_llm_id}) is not a chat model")
            if not TenantLLMService.get_api_key(current_user.id, requested_llm_id):
                return get_data_error_result(message=f"Model({requested_llm_id}) not authorized")
        if not llm_id:
            return get_data_error_result(message="No available chat model. Please ask an administrator to distribute one.")
        if is_create and not rerank_id:
            rerank_id = resolve_default_rerank_id(tenant)
        if rerank_id:
            rerank_id, rerank_error = normalize_requested_rerank_id(rerank_id)
            if rerank_error and "rerank_id" in req:
                return get_data_error_result(message=rerank_error)
        if is_create or "rerank_id" in req:
            req["rerank_id"] = rerank_id or ""

        # Use default prologue if not provided
        if not prompt_config.get("prologue"):
            prompt_config["prologue"] = "你好！有什么可以帮助你的吗？"

        if not dialog_id:
            dia = {
                "id": get_uuid(),
                "tenant_id": current_user.id,
                "name": name,
                "kb_ids": kb_ids,
                "description": description,
                "embd_id": embd_id,
                "llm_id": llm_id,
                "llm_setting": llm_setting,
                "prompt_config": prompt_config,
                "meta_data_filter": meta_data_filter,
                "top_n": top_n,
                "top_k": top_k,
                "rerank_id": rerank_id,
                "similarity_threshold": similarity_threshold,
                "vector_similarity_weight": vector_similarity_weight,
                "icon": icon
            }
            if not DialogService.save(**dia):
                return get_data_error_result(message="Fail to new a dialog!")
            return get_json_result(data=dia)
        else:
            del req["dialog_id"]
            if "kb_names" in req:
                del req["kb_names"]
            # Ensure prompt_config is included in update
            req["embd_id"] = embd_id
            req["llm_id"] = llm_id
            req["prompt_config"] = prompt_config
            if not DialogService.update_by_id(dialog_id, req):
                return get_data_error_result(message="Dialog not found!")
            e, dia = DialogService.get_by_id(dialog_id)
            if not e:
                return get_data_error_result(message="Fail to update a dialog!")
            dia = dia.to_dict()
            dia.update(req)
            dia["kb_ids"], dia["kb_names"] = get_kb_names(dia["kb_ids"])
            return get_json_result(data=dia)
    except Exception as e:
        return server_error_response(e)


@manager.route('/get', methods=['GET'])  # noqa: F821
@login_required
def get():
    dialog_id = request.args["dialog_id"]
    try:
        e, dia = DialogService.get_by_id(dialog_id)
        if not e:
            return get_data_error_result(message="Dialog not found!")
        repair_dialog_knowledge_binding(dia)
        dia = dia.to_dict()
        prompt_config = dia.get("prompt_config") or {}
        prompt_config.pop("toc_enhance", None)
        prompt_config["reasoning"] = resolve_reasoning_enabled(prompt_config)
        dia["prompt_config"] = prompt_config
        dia["kb_ids"], dia["kb_names"] = get_kb_names(dia["kb_ids"])
        e, tenant = TenantService.get_by_id(current_user.id)
        if not dia.get("embd_id"):
            kbs = KnowledgebaseService.get_by_ids(dia.get("kb_ids", []))
            try:
                embedding_ids = get_kb_embedding_model_ids(kbs)
            except Exception:
                embedding_ids = []
            if embedding_ids:
                dia["embd_id"] = embedding_ids[0]
            elif e:
                dia["embd_id"] = resolve_default_model_id(tenant, LLMType.EMBEDDING.value)
        if e:
            if not dia.get("llm_id"):
                dia["llm_id"] = resolve_default_model_id(tenant, LLMType.CHAT.value)
        return get_json_result(data=dia)
    except Exception as e:
        return server_error_response(e)


def get_kb_names(kb_ids):
    ids, nms = [], []
    for kid in kb_ids:
        e, kb = KnowledgebaseService.get_by_id(kid)
        if not e or kb.status != StatusEnum.VALID.value:
            continue
        ids.append(kid)
        nms.append(kb.name)
    return ids, nms


@manager.route('/list', methods=['GET'])  # noqa: F821
@login_required
def list_dialogs():
    try:
        conversations = DialogService.query(
            tenant_id=current_user.id,
            status=StatusEnum.VALID.value,
            reverse=True,
            order_by=DialogService.model.create_time)
        normalized_conversations = []
        for dialog in conversations:
            repair_dialog_knowledge_binding(dialog)
            normalized_conversations.append(dialog.to_dict())
        conversations = normalized_conversations
        e, tenant = TenantService.get_by_id(current_user.id)
        for conversation in conversations:
            prompt_config = conversation.get("prompt_config") or {}
            prompt_config.pop("toc_enhance", None)
            prompt_config["reasoning"] = resolve_reasoning_enabled(prompt_config)
            conversation["prompt_config"] = prompt_config
            conversation["kb_ids"], conversation["kb_names"] = get_kb_names(conversation["kb_ids"])
            if not conversation.get("embd_id"):
                kbs = KnowledgebaseService.get_by_ids(conversation.get("kb_ids", []))
                try:
                    embedding_ids = get_kb_embedding_model_ids(kbs)
                except Exception:
                    embedding_ids = []
                if embedding_ids:
                    conversation["embd_id"] = embedding_ids[0]
                elif e:
                    conversation["embd_id"] = resolve_default_model_id(tenant, LLMType.EMBEDDING.value)
            if e:
                if not conversation.get("llm_id"):
                    conversation["llm_id"] = resolve_default_model_id(tenant, LLMType.CHAT.value)
        return get_json_result(data=conversations)
    except Exception as e:
        return server_error_response(e)


@manager.route('/next', methods=['POST'])  # noqa: F821
@login_required
async def list_dialogs_next():
    args = request.args
    keywords = args.get("keywords", "")
    page_number = int(args.get("page", 0))
    items_per_page = int(args.get("page_size", 0))
    parser_id = args.get("parser_id")
    orderby = args.get("orderby", "create_time")
    if args.get("desc", "true").lower() == "false":
        desc = False
    else:
        desc = True

    req = await request.get_json()
    owner_ids = req.get("owner_ids", [])
    try:
        if not owner_ids:
            # tenants = TenantService.get_joined_tenants_by_user_id(current_user.id)
            # tenants = [tenant["tenant_id"] for tenant in tenants]
            tenants = [] # keep it here
            dialogs, total = DialogService.get_by_tenant_ids(
                tenants, current_user.id, page_number,
                items_per_page, orderby, desc, keywords, parser_id)
        else:
            tenants = owner_ids
            dialogs, total = DialogService.get_by_tenant_ids(
                tenants, current_user.id, 0,
                0, orderby, desc, keywords, parser_id)
            dialogs = [dialog for dialog in dialogs if dialog["tenant_id"] in tenants]
            total = len(dialogs)
            if page_number and items_per_page:
                dialogs = dialogs[(page_number-1)*items_per_page:page_number*items_per_page]
        e, tenant = TenantService.get_by_id(current_user.id)
        for dialog in dialogs:
            prompt_config = dialog.get("prompt_config") or {}
            prompt_config.pop("toc_enhance", None)
            prompt_config["reasoning"] = resolve_reasoning_enabled(prompt_config)
            dialog["prompt_config"] = prompt_config
            if e:
                if not dialog.get("llm_id"):
                    dialog["llm_id"] = resolve_default_model_id(tenant, LLMType.CHAT.value)
        return get_json_result(data={"dialogs": dialogs, "total": total})
    except Exception as e:
        return server_error_response(e)


@manager.route('/rm', methods=['POST'])  # noqa: F821
@login_required
@validate_request("dialog_ids")
async def rm():
    req = await request.json
    dialog_list=[]
    tenants = UserTenantService.query(user_id=current_user.id)
    try:
        for id in req["dialog_ids"]:
            for tenant in tenants:
                if DialogService.query(tenant_id=tenant.tenant_id, id=id):
                    break
            else:
                return get_json_result(
                    data=False, message='Only owner of dialog authorized for this operation.',
                    code=RetCode.OPERATING_ERROR)
            dialog_list.append({"id": id,"status":StatusEnum.INVALID.value})
        DialogService.update_many_by_id(dialog_list)
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)
