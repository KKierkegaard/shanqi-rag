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
#  limitations under the License
#
import json
import logging
import os
import os.path
import pathlib
import re
import shutil
import subprocess
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

import requests
from quart import request, make_response
from api.apps import current_user, login_required


def admin_required(f):
    """Require the user to be a superuser (admin) to access this endpoint."""
    import functools
    @functools.wraps(f)
    async def wrapper(*args, **kwargs):
        if not getattr(current_user, 'is_superuser', False):
            return get_data_error_result(message="Only administrators can perform this operation.")
        return await f(*args, **kwargs)
    return wrapper
from api.common.check_team_permission import (
    check_kb_team_permission,
    check_kb_team_write_permission,
)
from api.constants import FILE_NAME_LEN_LIMIT, IMG_BASE64_PREFIX
from api.db import VALID_FILE_TYPES, FileType
from api.db.db_models import Task
from api.db.services import duplicate_name
from api.db.services.document_service import DocumentService, doc_upload_and_parse
from api.db.services.file2document_service import File2DocumentService
from api.db.services.file_service import FileService
from api.db.services.knowledgebase_service import KnowledgebaseService
from api.db.services.task_service import TaskService, cancel_all_task_of
from common.misc_utils import get_uuid
from api.utils.api_utils import (
    get_data_error_result,
    get_json_result,
    server_error_response,
    validate_request, request_json,
)
from api.utils.file_utils import filename_type, thumbnail, validate_upload_files
from common.file_utils import get_project_base_directory
from common.constants import RetCode, VALID_TASK_STATUS, ParserType, TaskStatus
from api.utils.web_utils import CONTENT_TYPE_MAP, html2pdf, is_valid_url
from deepdoc.parser.html_parser import RAGFlowHtmlParser
from rag.nlp import search, rag_tokenizer
from common import settings

DEFAULT_GOTENBERG_REQUEST_TIMEOUT_SECONDS = 600.0


def _get_gotenberg_request_timeout() -> float:
    raw_value = os.environ.get(
        "GOTENBERG_REQUEST_TIMEOUT_SECONDS",
        str(int(DEFAULT_GOTENBERG_REQUEST_TIMEOUT_SECONDS)),
    )
    try:
        return max(float(raw_value), 1.0)
    except (TypeError, ValueError):
        return DEFAULT_GOTENBERG_REQUEST_TIMEOUT_SECONDS


RERUN_SYNCED_PARSER_CONFIG_KEYS = {
    "auto_keywords",
    "auto_questions",
    "chunk_token_num",
    "delimiter",
    "html4excel",
    "layout_recognize",
    "overlapped_percent",
    "task_page_size",
    "toc_extraction",
}


def _build_rerun_parser_config(kb_parser_config):
    if not kb_parser_config:
        return {}
    return {
        key: kb_parser_config[key]
        for key in RERUN_SYNCED_PARSER_CONFIG_KEYS
        if key in kb_parser_config
    }


def _ensure_blob_bytes(blob):
    if isinstance(blob, bytes):
        return blob
    if isinstance(blob, bytearray):
        return bytes(blob)
    if isinstance(blob, str):
        return blob.encode("utf-8")
    return bytes(blob)


def _get_soffice_bin() -> str:
    office_bin = shutil.which("soffice") or shutil.which("libreoffice")
    if not office_bin:
        raise RuntimeError("未找到 LibreOffice/soffice，无法生成预览 PDF")
    return office_bin


def _convert_office_blob_to_pdf(blob, ext: str) -> bytes:
    blob_bytes = _ensure_blob_bytes(blob)
    with tempfile.TemporaryDirectory(prefix="ragflow-preview-") as tmpdir:
        tmp_path = Path(tmpdir)
        input_path = tmp_path / f"input.{ext}"
        output_dir = tmp_path / "output"
        office_home = tmp_path / "office-home"
        office_runtime = tmp_path / "office-runtime"
        office_profile = tmp_path / "office-profile"

        output_dir.mkdir(parents=True, exist_ok=True)
        office_home.mkdir(parents=True, exist_ok=True)
        office_runtime.mkdir(parents=True, exist_ok=True)
        office_profile.mkdir(parents=True, exist_ok=True)
        os.chmod(office_runtime, 0o700)

        input_path.write_bytes(blob_bytes)
        cmd = [
            _get_soffice_bin(),
            f"-env:UserInstallation={office_profile.as_uri()}",
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--nolockcheck",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_dir),
            str(input_path),
        ]
        env = os.environ.copy()
        env["HOME"] = str(office_home)
        env["XDG_RUNTIME_DIR"] = str(office_runtime)
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr or result.stdout or "LibreOffice 转 PDF 失败")

        pdf_path = output_dir / "input.pdf"
        if not pdf_path.exists():
            raise RuntimeError("PDF 转换完成，但未找到输出文件")
        return pdf_path.read_bytes()


def _convert_office_preview(blob, ext: str) -> bytes:
    gotenberg_url = os.environ.get("GOTENBERG_URL", "").rstrip("/")
    if gotenberg_url:
        files = {"files": (f"input.{ext}", _ensure_blob_bytes(blob))}
        resp = requests.post(
            f"{gotenberg_url}/forms/libreoffice/convert",
            files=files,
            timeout=_get_gotenberg_request_timeout(),
        )
        if resp.status_code == 200:
            return resp.content
        logging.warning(
            "Gotenberg conversion failed for .%s preview: HTTP %s %s. Falling back to local soffice.",
            ext,
            resp.status_code,
            resp.text[:200],
        )

    return _convert_office_blob_to_pdf(blob, ext)


def _resolve_admin_download_storage(doc):
    from api.db.services.file_service import FileService

    encrypted_original_storage = FileService.get_encrypted_original_storage_address(doc)
    if encrypted_original_storage:
        return encrypted_original_storage
    if FileService.is_encrypted_upload(doc):
        doc_id = doc.get("id") if isinstance(doc, dict) else doc.id
        raise FileNotFoundError(
            f"Encrypted original file is missing for document {doc_id}; refusing to download decrypted parsed file."
        )

    doc_id = doc.get("id") if isinstance(doc, dict) else doc.id
    return File2DocumentService.get_storage_address(doc_id=doc_id)


def _resolve_admin_download_filename(doc):
    from api.db.services.file_service import FileService

    meta_fields = FileService.get_document_meta_fields(doc)
    if FileService.is_encrypted_upload(doc):
        original_name = meta_fields.get(FileService.ORIGINAL_FILE_NAME_META_KEY)
        if original_name:
            return original_name
    return doc.get("name") if isinstance(doc, dict) else doc.name


def _strip_upload_blobs(files):
    return [doc for doc, _ in files]


@manager.route("/upload", methods=["POST"])  # noqa: F821
@login_required
@validate_request("kb_id")
async def upload():
    form = await request.form
    kb_id = form.get("kb_id")
    if not kb_id:
        return get_json_result(data=False, message='Lack of "KB ID"', code=RetCode.ARGUMENT_ERROR)
    files = await request.files
    if "file" not in files:
        return get_json_result(data=False, message="No file part!", code=RetCode.ARGUMENT_ERROR)

    file_objs = files.getlist("file")
    for file_obj in file_objs:
        if file_obj.filename == "":
            return get_json_result(data=False, message="No file selected!", code=RetCode.ARGUMENT_ERROR)
        if len(file_obj.filename.encode("utf-8")) > FILE_NAME_LEN_LIMIT:
            return get_json_result(data=False, message=f"File name must be {FILE_NAME_LEN_LIMIT} bytes or less.", code=RetCode.ARGUMENT_ERROR)

    ok, msg = validate_upload_files(file_objs)
    if not ok:
        return get_json_result(data=False, message=msg, code=RetCode.DATA_ERROR)

    e, kb = KnowledgebaseService.get_by_id(kb_id)
    if not e:
        raise LookupError("Can't find this knowledgebase!")
    if not check_kb_team_write_permission(kb, current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)

    encrypted = form.get("encrypted", "auto")
    err, files = FileService.upload_document(kb, file_objs, current_user.id, encrypted=encrypted)
    if err:
        return get_json_result(data=_strip_upload_blobs(files), message="\n".join(err), code=RetCode.SERVER_ERROR)

    if not files:
        return get_json_result(data=files, message="There seems to be an issue with your file format. Please verify it is correct and not corrupted.", code=RetCode.DATA_ERROR)
    files = _strip_upload_blobs(files)  # remove the blob

    return get_json_result(data=files)


@manager.route("/web_crawl", methods=["POST"])  # noqa: F821
@login_required
@validate_request("kb_id", "name", "url")
async def web_crawl():
    form = await request.form
    kb_id = form.get("kb_id")
    if not kb_id:
        return get_json_result(data=False, message='Lack of "KB ID"', code=RetCode.ARGUMENT_ERROR)
    name = form.get("name")
    url = form.get("url")
    if not is_valid_url(url):
        return get_json_result(data=False, message="The URL format is invalid", code=RetCode.ARGUMENT_ERROR)
    e, kb = KnowledgebaseService.get_by_id(kb_id)
    if not e:
        raise LookupError("Can't find this knowledgebase!")
    if not check_kb_team_write_permission(kb, current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)

    blob = html2pdf(url)
    if not blob:
        return server_error_response(ValueError("Download failure."))

    root_folder = FileService.get_root_folder(current_user.id)
    pf_id = root_folder["id"]
    FileService.init_knowledgebase_docs(pf_id, current_user.id)
    kb_root_folder = FileService.get_kb_folder(current_user.id)
    kb_folder = FileService.new_a_file_from_kb(kb.tenant_id, kb.name, kb_root_folder["id"])

    try:
        filename = duplicate_name(DocumentService.query, name=name + ".pdf", kb_id=kb.id)
        filetype = filename_type(filename)
        if filetype == FileType.OTHER.value:
            raise RuntimeError("This type of file has not been supported yet!")

        location = filename
        while settings.STORAGE_IMPL.obj_exist(kb_id, location):
            location += "_"
        settings.STORAGE_IMPL.put(kb_id, location, blob)
        doc = {
            "id": get_uuid(),
            "kb_id": kb.id,
            "parser_id": kb.parser_id,
            "parser_config": kb.parser_config,
            "created_by": current_user.id,
            "type": filetype,
            "name": filename,
            "location": location,
            "size": len(blob),
            "thumbnail": thumbnail(filename, blob),
            "suffix": Path(filename).suffix.lstrip("."),
        }
        if doc["type"] == FileType.VISUAL:
            doc["parser_id"] = ParserType.PICTURE.value
        if doc["type"] == FileType.AURAL:
            doc["parser_id"] = ParserType.AUDIO.value
        if re.search(r"\.(ppt|pptx|pages)$", filename):
            doc["parser_id"] = ParserType.PRESENTATION.value
        if re.search(r"\.(eml)$", filename):
            doc["parser_id"] = ParserType.EMAIL.value
        DocumentService.insert(doc)
        FileService.add_file_from_kb(doc, kb_folder["id"], kb.tenant_id)
    except Exception as e:
        return server_error_response(e)
    return get_json_result(data=True)


@manager.route("/create", methods=["POST"])  # noqa: F821
@login_required
@validate_request("name", "kb_id")
async def create():
    req = await request_json()
    kb_id = req["kb_id"]
    if not kb_id:
        return get_json_result(data=False, message='Lack of "KB ID"', code=RetCode.ARGUMENT_ERROR)
    if len(req["name"].encode("utf-8")) > FILE_NAME_LEN_LIMIT:
        return get_json_result(data=False, message=f"File name must be {FILE_NAME_LEN_LIMIT} bytes or less.", code=RetCode.ARGUMENT_ERROR)

    if req["name"].strip() == "":
        return get_json_result(data=False, message="File name can't be empty.", code=RetCode.ARGUMENT_ERROR)
    req["name"] = req["name"].strip()

    try:
        e, kb = KnowledgebaseService.get_by_id(kb_id)
        if not e:
            return get_data_error_result(message="Can't find this knowledgebase!")
        if not check_kb_team_write_permission(kb, current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)

        if DocumentService.query(name=req["name"], kb_id=kb_id):
            return get_data_error_result(message="Duplicated document name in the same knowledgebase.")

        kb_root_folder = FileService.get_kb_folder(kb.tenant_id)
        if not kb_root_folder:
            return get_data_error_result(message="Cannot find the root folder.")
        kb_folder = FileService.new_a_file_from_kb(
            kb.tenant_id,
            kb.name,
            kb_root_folder["id"],
        )
        if not kb_folder:
            return get_data_error_result(message="Cannot find the kb folder for this file.")

        doc = DocumentService.insert(
            {
                "id": get_uuid(),
                "kb_id": kb.id,
                "parser_id": kb.parser_id,
                "pipeline_id": kb.pipeline_id,
                "parser_config": kb.parser_config,
                "created_by": current_user.id,
                "type": FileType.VIRTUAL,
                "name": req["name"],
                "suffix": Path(req["name"]).suffix.lstrip("."),
                "location": "",
                "size": 0,
            }
        )

        FileService.add_file_from_kb(doc.to_dict(), kb_folder["id"], kb.tenant_id)

        return get_json_result(data=doc.to_json())
    except Exception as e:
        return server_error_response(e)


@manager.route("/list", methods=["POST"])  # noqa: F821
@login_required
async def list_docs():
    kb_id = request.args.get("kb_id")
    if not kb_id:
        return get_json_result(data=False, message='Lack of "KB ID"', code=RetCode.ARGUMENT_ERROR)
    e, kb = KnowledgebaseService.get_by_id(kb_id)
    if not e:
        return get_data_error_result(message="Can't find this knowledgebase!")
    if not getattr(current_user, 'is_superuser', False) and not check_kb_team_permission(kb, current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
    keywords = request.args.get("keywords", "")

    page_number = int(request.args.get("page", 0))
    items_per_page = int(request.args.get("page_size", 0))
    orderby = request.args.get("orderby", "create_time")
    if request.args.get("desc", "true").lower() == "false":
        desc = False
    else:
        desc = True
    create_time_from = int(request.args.get("create_time_from", 0))
    create_time_to = int(request.args.get("create_time_to", 0))

    req = await request.get_json()

    run_status = req.get("run_status", [])
    if run_status:
        invalid_status = {s for s in run_status if s not in VALID_TASK_STATUS}
        if invalid_status:
            return get_data_error_result(message=f"Invalid filter run status conditions: {', '.join(invalid_status)}")

    types = req.get("types", [])
    if types:
        invalid_types = {t for t in types if t not in VALID_FILE_TYPES}
        if invalid_types:
            return get_data_error_result(message=f"Invalid filter conditions: {', '.join(invalid_types)} type{'s' if len(invalid_types) > 1 else ''}")

    suffix = req.get("suffix", [])

    try:
        docs, tol = DocumentService.get_by_kb_id(kb_id, page_number, items_per_page, orderby, desc, keywords, run_status, types, suffix)

        if create_time_from or create_time_to:
            filtered_docs = []
            for doc in docs:
                doc_create_time = doc.get("create_time", 0)
                if (create_time_from == 0 or doc_create_time >= create_time_from) and (create_time_to == 0 or doc_create_time <= create_time_to):
                    filtered_docs.append(doc)
            docs = filtered_docs

        for doc_item in docs:
            if doc_item["thumbnail"] and not doc_item["thumbnail"].startswith(IMG_BASE64_PREFIX):
                doc_item["thumbnail"] = f"/v1/document/image/{kb_id}-{doc_item['thumbnail']}"
            if doc_item.get("source_type"):
                doc_item["source_type"] = doc_item["source_type"].split("/")[0]

        return get_json_result(data={"total": tol, "docs": docs})
    except Exception as e:
        return server_error_response(e)


@manager.route("/filter", methods=["POST"])  # noqa: F821
@login_required
async def get_filter():
    req = await request.get_json()

    kb_id = req.get("kb_id")
    if not kb_id:
        return get_json_result(data=False, message='Lack of "KB ID"', code=RetCode.ARGUMENT_ERROR)
    e, kb = KnowledgebaseService.get_by_id(kb_id)
    if not e:
        return get_data_error_result(message="Can't find this knowledgebase!")
    if not getattr(current_user, 'is_superuser', False) and not check_kb_team_permission(kb, current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)

    keywords = req.get("keywords", "")

    suffix = req.get("suffix", [])

    run_status = req.get("run_status", [])
    if run_status:
        invalid_status = {s for s in run_status if s not in VALID_TASK_STATUS}
        if invalid_status:
            return get_data_error_result(message=f"Invalid filter run status conditions: {', '.join(invalid_status)}")

    types = req.get("types", [])
    if types:
        invalid_types = {t for t in types if t not in VALID_FILE_TYPES}
        if invalid_types:
            return get_data_error_result(message=f"Invalid filter conditions: {', '.join(invalid_types)} type{'s' if len(invalid_types) > 1 else ''}")

    try:
        filter, total = DocumentService.get_filter_by_kb_id(kb_id, keywords, run_status, types, suffix)
        return get_json_result(data={"total": total, "filter": filter})
    except Exception as e:
        return server_error_response(e)


@manager.route("/infos", methods=["POST"])  # noqa: F821
@login_required
async def doc_infos():
    req = await request_json()
    doc_ids = req["doc_ids"]
    for doc_id in doc_ids:
        if not DocumentService.accessible(doc_id, current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
    docs = DocumentService.get_by_ids(doc_ids)
    return get_json_result(data=list(docs.dicts()))


@manager.route("/thumbnails", methods=["GET"])  # noqa: F821
# @login_required
def thumbnails():
    doc_ids = request.args.getlist("doc_ids")
    if not doc_ids:
        return get_json_result(data=False, message='Lack of "Document ID"', code=RetCode.ARGUMENT_ERROR)

    try:
        docs = DocumentService.get_thumbnails(doc_ids)

        for doc_item in docs:
            if doc_item["thumbnail"] and not doc_item["thumbnail"].startswith(IMG_BASE64_PREFIX):
                doc_item["thumbnail"] = f"/v1/document/image/{doc_item['kb_id']}-{doc_item['thumbnail']}"

        return get_json_result(data={d["id"]: d["thumbnail"] for d in docs})
    except Exception as e:
        return server_error_response(e)


@manager.route("/change_status", methods=["POST"])  # noqa: F821
@login_required
@validate_request("doc_ids", "status")
async def change_status():
    req = await request.get_json()
    doc_ids = req.get("doc_ids", [])
    status = str(req.get("status", ""))

    if status not in ["0", "1"]:
        return get_json_result(data=False, message='"Status" must be either 0 or 1!', code=RetCode.ARGUMENT_ERROR)

    result = {}
    for doc_id in doc_ids:
        if not DocumentService.accessible4deletion(doc_id, current_user.id):
            result[doc_id] = {"error": "No authorization."}
            continue

        try:
            e, doc = DocumentService.get_by_id(doc_id)
            if not e:
                result[doc_id] = {"error": "No authorization."}
                continue
            e, kb = KnowledgebaseService.get_by_id(doc.kb_id)
            if not e:
                result[doc_id] = {"error": "Can't find this knowledgebase!"}
                continue
            if not DocumentService.update_by_id(doc_id, {"status": str(status)}):
                result[doc_id] = {"error": "Database error (Document update)!"}
                continue

            status_int = int(status)
            if not settings.docStoreConn.update({"doc_id": doc_id}, {"available_int": status_int}, search.index_name(kb.tenant_id), doc.kb_id):
                result[doc_id] = {"error": "Database error (docStore update)!"}
            result[doc_id] = {"status": status}
        except Exception as e:
            result[doc_id] = {"error": f"Internal server error: {str(e)}"}

    return get_json_result(data=result)


@manager.route("/rm", methods=["POST"])  # noqa: F821
@login_required
@validate_request("doc_id")
async def rm():
    req = await request_json()
    doc_ids = req["doc_id"]
    if isinstance(doc_ids, str):
        doc_ids = [doc_ids]

    for doc_id in doc_ids:
        if not DocumentService.accessible4deletion(doc_id, current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)

    errors = FileService.delete_docs(doc_ids, current_user.id)

    if errors:
        return get_json_result(data=False, message=errors, code=RetCode.SERVER_ERROR)

    return get_json_result(data=True)


@manager.route("/run", methods=["POST"])  # noqa: F821
@login_required
@validate_request("doc_ids", "run")
async def run():
    req = await request_json()
    for doc_id in req["doc_ids"]:
        if not DocumentService.accessible4deletion(doc_id, current_user.id):
            return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
    try:
        kb_table_num_map = {}
        for id in req["doc_ids"]:
            info = {"run": str(req["run"]), "progress": 0}
            if str(req["run"]) == TaskStatus.RUNNING.value and req.get("delete", False):
                info["progress_msg"] = ""
                info["chunk_num"] = 0
                info["token_num"] = 0

            tenant_id = DocumentService.get_tenant_id(id)
            if not tenant_id:
                return get_data_error_result(message="Tenant not found!")
            e, doc = DocumentService.get_by_id(id)
            if not e:
                return get_data_error_result(message="Document not found!")
            if str(req["run"]) == TaskStatus.CANCEL.value:
                if str(doc.run) == TaskStatus.RUNNING.value:
                    cancel_all_task_of(id)
                else:
                    return get_data_error_result(message="Cannot cancel a task that is not in RUNNING status")
            if all([("delete" not in req or req["delete"]), str(req["run"]) == TaskStatus.RUNNING.value, str(doc.run) == TaskStatus.DONE.value]):
                DocumentService.clear_chunk_num_when_rerun(doc.id)

            DocumentService.update_by_id(id, info)
            if req.get("delete", False):
                TaskService.filter_delete([Task.doc_id == id])
                if settings.docStoreConn.indexExist(search.index_name(tenant_id), doc.kb_id):
                    settings.docStoreConn.delete({"doc_id": id}, search.index_name(tenant_id), doc.kb_id)

            if str(req["run"]) == TaskStatus.RUNNING.value:
                ok, kb = KnowledgebaseService.get_by_id(doc.kb_id)
                if not ok:
                    return get_data_error_result(message="Knowledgebase not found!")
                rerun_parser_config = _build_rerun_parser_config(kb.parser_config)
                if rerun_parser_config:
                    DocumentService.update_parser_config(id, rerun_parser_config)
                    e, doc = DocumentService.get_by_id(id)
                    if not e:
                        return get_data_error_result(message="Document not found!")
                doc = doc.to_dict()
                DocumentService.run(tenant_id, doc, kb_table_num_map)

        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route("/rename", methods=["POST"])  # noqa: F821
@login_required
@validate_request("doc_id", "name")
async def rename():
    req = await request_json()
    if not DocumentService.accessible4deletion(req["doc_id"], current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
    try:
        e, doc = DocumentService.get_by_id(req["doc_id"])
        if not e:
            return get_data_error_result(message="Document not found!")
        if pathlib.Path(req["name"].lower()).suffix != pathlib.Path(doc.name.lower()).suffix:
            return get_json_result(data=False, message="The extension of file can't be changed", code=RetCode.ARGUMENT_ERROR)
        if len(req["name"].encode("utf-8")) > FILE_NAME_LEN_LIMIT:
            return get_json_result(data=False, message=f"File name must be {FILE_NAME_LEN_LIMIT} bytes or less.", code=RetCode.ARGUMENT_ERROR)

        for d in DocumentService.query(name=req["name"], kb_id=doc.kb_id):
            if d.name == req["name"]:
                return get_data_error_result(message="Duplicated document name in the same knowledgebase.")

        if not DocumentService.update_by_id(req["doc_id"], {"name": req["name"]}):
            return get_data_error_result(message="Database error (Document rename)!")

        informs = File2DocumentService.get_by_document_id(req["doc_id"])
        if informs:
            e, file = FileService.get_by_id(informs[0].file_id)
            FileService.update_by_id(file.id, {"name": req["name"]})

        tenant_id = DocumentService.get_tenant_id(req["doc_id"])
        title_tks = rag_tokenizer.tokenize(req["name"])
        es_body = {
            "docnm_kwd": req["name"],
            "title_tks": title_tks,
            "title_sm_tks": rag_tokenizer.fine_grained_tokenize(title_tks),
        }
        if settings.docStoreConn.indexExist(search.index_name(tenant_id), doc.kb_id):
            settings.docStoreConn.update(
                {"doc_id": req["doc_id"]},
                es_body,
                search.index_name(tenant_id),
                doc.kb_id,
            )

        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route("/get/<doc_id>", methods=["GET"])  # noqa: F821
@login_required
async def get(doc_id):
    try:
        e, doc = DocumentService.get_by_id(doc_id)
        if not e:
            return get_data_error_result(message="Document not found!")
        if not DocumentService.accessible(doc_id, current_user.id):
            return get_json_result(data=False, message='No authorization.', code=RetCode.AUTHENTICATION_ERROR)

        b, n = File2DocumentService.get_storage_address(doc_id=doc_id)
        response = await make_response(settings.STORAGE_IMPL.get(b, n))
        ext = re.search(r"\.([^.]+)$", doc.name.lower())
        ext = ext.group(1) if ext else None
        if ext:
            content_type = CONTENT_TYPE_MAP.get(ext, f"application/{ext}")
            response.headers.set("Content-Type", content_type)
        return response
    except Exception as e:
        return server_error_response(e)


@manager.route("/preview/<doc_id>", methods=["GET"])  # noqa: F821
@login_required
async def preview(doc_id):
    """
    Convert office documents to PDF and return it, so the frontend can render it uniformly with pdf.js.
    Falls back to the original file for already-PDF documents.
    """
    try:
        e, doc = DocumentService.get_by_id(doc_id)
        if not e:
            return get_data_error_result(message="Document not found!")
        if not DocumentService.accessible(doc_id, current_user.id):
            return get_json_result(data=False, message='No authorization.', code=RetCode.AUTHENTICATION_ERROR)

        b, n = File2DocumentService.get_storage_address(doc_id=doc_id)
        blob = settings.STORAGE_IMPL.get(b, n)
        if not blob:
            return get_data_error_result(message="File content not found!")

        ext = re.search(r"\.([^.]+)$", doc.name.lower())
        ext = ext.group(1) if ext else ""
        if ext == "pdf":
            # Already a PDF, return as-is
            response = await make_response(blob)
            response.headers.set("Content-Type", "application/pdf")
            return response

        if ext not in ("docx", "pptx", "doc", "ppt"):
            return get_data_error_result(message=f"Preview not supported for .{ext} files.")

        pdf_bytes = _convert_office_preview(blob, ext)

        response = await make_response(pdf_bytes)
        response.headers.set("Content-Type", "application/pdf")
        return response

    except Exception as e:
        return server_error_response(e)


@manager.route("/preview_image/<doc_id>", methods=["GET"])  # noqa: F821
@login_required
async def preview_image(doc_id):
    """
    Parse an image via MinerU (OCR + layout) and return the extracted text/table as HTML.
    Falls back to plain text on failure.
    """
    from rag.app.picture import _parse_image_via_mineru_api
    from api.utils.web_utils import html2pdf

    try:
        e, doc = DocumentService.get_by_id(doc_id)
        if not e:
            return get_data_error_result(message="Document not found!")
        if not DocumentService.accessible(doc_id, current_user.id):
            return get_json_result(data=False, message='No authorization.', code=RetCode.AUTHENTICATION_ERROR)

        b, n = File2DocumentService.get_storage_address(doc_id=doc_id)
        blob = settings.STORAGE_IMPL.get(b, n)
        if not blob:
            return get_data_error_result(message="File content not found!")

        ext = re.search(r"\.([^.]+)$", doc.name.lower())
        ext = ext.group(1) if ext else ""

        # MinerU only works for images
        use_mineru = bool(os.environ.get("MINERU_APISERVER", "").strip())
        if not use_mineru:
            msg = "(MinerU 未启用，无法解析图片。请设置 MINERU_APISERVER 环境变量。)"
            response = await make_response(f"<p>{msg}</p>")
            response.headers.set("Content-Type", "text/html; charset=utf-8")
            return response

        sections, tables = _parse_image_via_mineru_api(
            blob, doc.name, lang="Chinese"
        )

        html_parts = []
        for text, _ in sections:
            html_parts.append(f"<p>{text}</p>")

        # Convert MinerU table blocks to HTML tables
        for tbl in tables:
            html_parts.append("<table border='1' style='border-collapse:collapse;width:100%;margin:8px 0'>")
            rows = tbl.get("content", [[]])
            for row in rows:
                html_parts.append("<tr>")
                for cell in row:
                    html_parts.append(f"<td style='padding:4px'>{cell}</td>")
                html_parts.append("</tr>")
            html_parts.append("</table>")

        response = await make_response("\n".join(html_parts))
        response.headers.set("Content-Type", "text/html; charset=utf-8")
        return response

    except Exception as e:
        return server_error_response(e)


@manager.route("/preview_spreadsheet/<doc_id>", methods=["GET"])  # noqa: F821
@login_required
async def preview_spreadsheet(doc_id):
    """
    Convert xlsx/xls to PDF and return it, so the frontend renders it uniformly with pdf.js.
    """
    try:
        e, doc = DocumentService.get_by_id(doc_id)
        if not e:
            return get_data_error_result(message="Document not found!")
        if not DocumentService.accessible(doc_id, current_user.id):
            return get_json_result(data=False, message='No authorization.', code=RetCode.AUTHENTICATION_ERROR)

        b, n = File2DocumentService.get_storage_address(doc_id=doc_id)
        blob = settings.STORAGE_IMPL.get(b, n)
        if not blob:
            return get_data_error_result(message="File content not found!")

        if not re.search(r"\.(xlsx|xls)$", doc.name, re.IGNORECASE):
            return get_data_error_result(message="Preview only supports .xlsx / .xls")

        ext = "xlsx" if re.search(r"\.xlsx?$", doc.name, re.IGNORECASE) else "xls"
        pdf_bytes = _convert_office_preview(blob, ext)

        response = await make_response(pdf_bytes)
        response.headers.set("Content-Type", "application/pdf")
        return response
    except Exception as e:
        return server_error_response(e)


@manager.route("/upload_and_parse", methods=["POST"])  # noqa: F821
@login_required
@validate_request("conversation_id")
async def upload_and_parse():
    files = await request.file
    if "file" not in files:
        return get_json_result(data=False, message="No file part!", code=RetCode.ARGUMENT_ERROR)

    file_objs = files.getlist("file")
    for file_obj in file_objs:
        if file_obj.filename == "":
            return get_json_result(data=False, message="No file selected!", code=RetCode.ARGUMENT_ERROR)

    form = await request.form
    doc_ids = doc_upload_and_parse(form.get("conversation_id"), file_objs, current_user.id)
    return get_json_result(data=doc_ids)


@manager.route("/parse", methods=["POST"])  # noqa: F821
@login_required
async def parse():
    url = await request.json.get("url") if await request.json else ""
    if url:
        if not is_valid_url(url):
            return get_json_result(data=False, message="The URL format is invalid", code=RetCode.ARGUMENT_ERROR)
        download_path = os.path.join(get_project_base_directory(), "logs/downloads")
        os.makedirs(download_path, exist_ok=True)
        from seleniumwire.webdriver import Chrome, ChromeOptions

        options = ChromeOptions()
        options.add_argument("--headless")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_experimental_option("prefs", {"download.default_directory": download_path, "download.prompt_for_download": False, "download.directory_upgrade": True, "safebrowsing.enabled": True})
        driver = Chrome(options=options)
        driver.get(url)
        res_headers = [r.response.headers for r in driver.requests if r and r.response]
        if len(res_headers) > 1:
            sections = RAGFlowHtmlParser().parser_txt(driver.page_source)
            driver.quit()
            return get_json_result(data="\n".join(sections))

        class File:
            filename: str
            filepath: str

            def __init__(self, filename, filepath):
                self.filename = filename
                self.filepath = filepath

            def read(self):
                with open(self.filepath, "rb") as f:
                    return f.read()

        r = re.search(r"filename=\"([^\"]+)\"", str(res_headers))
        if not r or not r.group(1):
            return get_json_result(data=False, message="Can't not identify downloaded file", code=RetCode.ARGUMENT_ERROR)
        f = File(r.group(1), os.path.join(download_path, r.group(1)))
        txt = FileService.parse_docs([f], current_user.id)
        return get_json_result(data=txt)

    files = await request.files
    if "file" not in files:
        return get_json_result(data=False, message="No file part!", code=RetCode.ARGUMENT_ERROR)

    file_objs = files.getlist("file")
    txt = FileService.parse_docs(file_objs, current_user.id)

    return get_json_result(data=txt)


@manager.route("/set_meta", methods=["POST"])  # noqa: F821
@login_required
@validate_request("doc_id", "meta")
async def set_meta():
    req = await request_json()
    if not DocumentService.accessible4deletion(req["doc_id"], current_user.id):
        return get_json_result(data=False, message="No authorization.", code=RetCode.AUTHENTICATION_ERROR)
    try:
        meta = json.loads(req["meta"])
        if not isinstance(meta, dict):
            return get_json_result(data=False, message="Only dictionary type supported.", code=RetCode.ARGUMENT_ERROR)
        for k, v in meta.items():
            if not isinstance(v, str) and not isinstance(v, int) and not isinstance(v, float):
                return get_json_result(data=False, message=f"The type is not supported: {v}", code=RetCode.ARGUMENT_ERROR)
    except Exception as e:
        return get_json_result(data=False, message=f"Json syntax error: {e}", code=RetCode.ARGUMENT_ERROR)
    if not isinstance(meta, dict):
        return get_json_result(data=False, message='Meta data should be in Json map format, like {"key": "value"}', code=RetCode.ARGUMENT_ERROR)

    try:
        e, doc = DocumentService.get_by_id(req["doc_id"])
        if not e:
            return get_data_error_result(message="Document not found!")
        if not DocumentService.update_by_id(req["doc_id"], {"meta_fields": meta}):
            return get_data_error_result(message="Database error (meta updates)!")

        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route("/image/<image_id>", methods=["GET"])  # noqa: F821
async def get_image(image_id):
    try:
        arr = image_id.split("-")
        if len(arr) != 2:
            return get_data_error_result(message="Image not found.")
        bkt, nm = image_id.split("-")
        response = await make_response(settings.STORAGE_IMPL.get(bkt, nm))
        response.headers.set("Content-Type", "image/JPEG")
        return response
    except Exception as e:
        return server_error_response(e)


# ─────────────────────────────────────────────────────────────────────────────
# Admin-only endpoints: list documents and batch download for a knowledge base
# ─────────────────────────────────────────────────────────────────────────────

@manager.route("/admin/list_by_kb", methods=["POST"])  # noqa: F821
@login_required
@admin_required
async def admin_list_docs_by_kb():
    """List all documents in a knowledge base. Admin only."""
    kb_id = request.args.get("kb_id")
    if not kb_id:
        return get_json_result(data=False, message='Lack of "KB ID"', code=RetCode.ARGUMENT_ERROR)

    page_number = int(request.args.get("page", 0))
    items_per_page = int(request.args.get("page_size", 0))
    orderby = request.args.get("orderby", "create_time")
    desc = request.args.get("desc", "true").lower() != "false"

    try:
        docs, tol = DocumentService.get_by_kb_id_admin(kb_id, page_number, items_per_page, orderby, desc)

        for doc_item in docs:
            if doc_item["thumbnail"] and not doc_item["thumbnail"].startswith(IMG_BASE64_PREFIX):
                doc_item["thumbnail"] = f"/v1/document/image/{kb_id}-{doc_item['thumbnail']}"
            if doc_item.get("source_type"):
                doc_item["source_type"] = doc_item["source_type"].split("/")[0]

        return get_json_result(data={"total": tol, "docs": docs})
    except Exception as e:
        return server_error_response(e)


@manager.route("/admin/download/<kb_id>", methods=["GET"])  # noqa: F821
@login_required
@admin_required
async def admin_batch_download(kb_id):
    """Batch download all documents in a knowledge base as a ZIP. Admin only."""
    try:
        docs, _ = DocumentService.get_by_kb_id_admin(kb_id, 0, 0, "create_time", False)

        if not docs:
            return get_data_error_result(message="No documents found in this knowledge base.")

        zip_buffer = BytesIO()
        failures = []
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for doc in docs:
                doc_id = doc.get("id")
                doc_name = _resolve_admin_download_filename(doc) or f"{doc_id}.bin"
                try:
                    bkt, nm = _resolve_admin_download_storage(doc)
                    blob = settings.STORAGE_IMPL.get(bkt, nm)
                    if blob is None:
                        raise FileNotFoundError(f"Storage object not found: bucket={bkt}, location={nm}")
                    zipf.writestr(doc_name, blob)
                except Exception as exc:
                    logging.exception("Admin batch download failed for document %s", doc_id)
                    failures.append(f"{doc_name}: {exc}")

        if failures:
            return get_data_error_result(
                message="Some documents could not be downloaded. " + "; ".join(failures[:5])
            )

        zip_buffer.seek(0)
        response = await make_response(zip_buffer.getvalue())
        e, kb = KnowledgebaseService.get_by_id(kb_id)
        kb_name = kb.name if e else kb_id
        safe_kb_name = re.sub(r'[<>:"/\\|?*]', '_', kb_name)
        response.headers.set("Content-Type", "application/zip")
        response.headers.set("Content-Disposition",
                            f"attachment; filename*=UTF-8''{safe_kb_name}_files.zip")
        return response
    except Exception as e:
        return server_error_response(e)


@manager.route("/admin/download_file/<doc_id>", methods=["GET"])  # noqa: F821
@login_required
@admin_required
async def admin_download_single_file(doc_id):
    """Download a single document. Admin only, bypasses normal access checks."""
    try:
        e, doc = DocumentService.get_by_id(doc_id)
        if not e:
            return get_data_error_result(message="Document not found!")
        bkt, nm = _resolve_admin_download_storage(doc)
        blob = settings.STORAGE_IMPL.get(bkt, nm)
        if blob is None:
            raise FileNotFoundError(f"Storage object not found: bucket={bkt}, location={nm}")
        response = await make_response(blob)
        download_name = _resolve_admin_download_filename(doc)
        ext = re.search(r"\.([^.]+)$", download_name.lower())
        ext = ext.group(1) if ext else None
        if ext:
            content_type = CONTENT_TYPE_MAP.get(ext, f"application/{ext}")
            response.headers.set("Content-Type", content_type)
        safe_doc_name = re.sub(r'[<>:"/\\|?*]', '_', download_name)
        response.headers.set(
            "Content-Disposition",
            f"attachment; filename*=UTF-8''{safe_doc_name}",
        )
        return response
    except Exception as e:
        return server_error_response(e)
