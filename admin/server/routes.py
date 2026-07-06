#
#  Copyright 2025 The InfiniFlow Authors. All Rights Reserved.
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

from flask import Blueprint, jsonify, request
from functools import wraps

from roles import RoleMgr
from services import UserMgr, UserServiceMgr, UserLoginHistoryMgr, UserModelUsageMgr, UserConversationMgr, ConversationFeedbackMgr, ActivityMgr, ServiceMgr, AdminLLMMgr, KnowledgebaseMgr, DocumentMgr
from responses import success_response, error_response
from exceptions import AdminException
from auth import login_admin, logout_admin
from common.versions import get_ragflow_version

admin_bp = Blueprint('admin', __name__, url_prefix='/api/v1/admin')


def handle_exceptions(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except AdminException as e:
            return error_response(str(e), code=e.code if hasattr(e, 'code') else 400)
        except Exception as e:
            return error_response(str(e), code=500)
    return decorated_function


def _resolve_admin_download_storage(doc):
    from api.db.services.file2document_service import File2DocumentService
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


# ============ Authentication ============

@admin_bp.route('/login', methods=['POST'])
@handle_exceptions
def admin_login():
    data = request.get_json()
    email = data.get('email', '')
    password = data.get('password', '')
    if not email or not password:
        return error_response("Email and password are required", code=400)
    result = login_admin(email, password)
    return result


@admin_bp.route('/logout', methods=['POST'])
@handle_exceptions
def admin_logout():
    from auth import logout_admin
    result = logout_admin()
    return result


@admin_bp.route('/version', methods=['GET'])
@handle_exceptions
def get_version():
    version = get_ragflow_version()
    return success_response({"version": version})


# ============ User Management ============

@admin_bp.route('/users', methods=['GET'])
@handle_exceptions
def list_users():
    users = UserMgr.get_all_users()
    return success_response(users)


@admin_bp.route('/users', methods=['POST'])
@handle_exceptions
def create_user():
    data = request.get_json() or {}
    username = data.get('username', '')
    nickname = data.get('nickname', '')
    password = data.get('password', '')
    role = data.get('role') or 'user'
    result = UserMgr.create_user(username, nickname, password, role)
    return success_response(result)


@admin_bp.route('/users/<username>', methods=['GET'])
@handle_exceptions
def get_user(username):
    details = UserMgr.get_user_details(username)
    if not details:
        return error_response("User not found", code=404)
    return success_response(details)


@admin_bp.route('/users/<username>', methods=['DELETE'])
@handle_exceptions
def delete_user(username):
    result = UserMgr.delete_user(username)
    return success_response(result)


@admin_bp.route('/users/<username>/password', methods=['PUT'])
@handle_exceptions
def update_password(username):
    data = request.get_json()
    new_password = data.get('password', '')
    result = UserMgr.update_user_password(username, new_password)
    return success_response({"message": result})


@admin_bp.route('/users/<username>/activate', methods=['PUT'])
@handle_exceptions
def update_activate_status(username):
    data = request.get_json()
    activate_status = data.get('activate_status', '')
    result = UserMgr.update_user_activate_status(username, activate_status)
    return success_response({"message": result})


@admin_bp.route('/users/<username>/role', methods=['PUT'])
@handle_exceptions
def update_user_role(username):
    data = request.get_json()
    new_role = data.get('role', '')
    result = UserMgr.update_user_role(username, new_role)
    return success_response(result)


# ============ User Data ============

@admin_bp.route('/users/<username>/datasets', methods=['GET'])
@handle_exceptions
def get_user_datasets(username):
    datasets = UserServiceMgr.get_user_datasets(username)
    return success_response(datasets)


@admin_bp.route('/users/<username>/agents', methods=['GET'])
@handle_exceptions
def get_user_agents(username):
    agents = UserServiceMgr.get_user_agents(username)
    return success_response(agents)


def _is_truthy_arg(value):
    return str(value).lower() in {"1", "true", "yes", "on"}


@admin_bp.route('/users/<username>/login-history', methods=['GET'])
@admin_bp.route('/users/<username>/login_history', methods=['GET'])
@handle_exceptions
def get_user_login_history(username):
    limit = request.args.get('limit', 100, type=int)
    offset = request.args.get('offset', 0, type=int)
    history = UserLoginHistoryMgr.get_user_login_history(username, limit=limit, offset=offset)
    count = UserLoginHistoryMgr.count_user_login_history(username)
    return success_response({"data": history, "total": count})


@admin_bp.route('/users/<username>/model-usage', methods=['GET'])
@admin_bp.route('/users/<username>/model_usage', methods=['GET'])
@handle_exceptions
def get_user_model_usage(username):
    if _is_truthy_arg(request.args.get('summary', 'false')):
        summary = UserModelUsageMgr.get_user_model_usage_summary(username)
        return success_response({"data": summary, "total": len(summary)})

    limit = request.args.get('limit', 100, type=int)
    offset = request.args.get('offset', 0, type=int)
    usage = UserModelUsageMgr.get_user_model_usage(username, limit=limit, offset=offset)
    count = UserModelUsageMgr.count_user_model_usage(username)
    return success_response({"data": usage, "total": count})


@admin_bp.route('/users/<username>/model-usage/summary', methods=['GET'])
@admin_bp.route('/users/<username>/model_usage/summary', methods=['GET'])
@handle_exceptions
def get_user_model_usage_summary(username):
    summary = UserModelUsageMgr.get_user_model_usage_summary(username)
    return success_response({"data": summary, "total": len(summary)})


@admin_bp.route('/users/<username>/conversations', methods=['GET'])
@handle_exceptions
def get_user_conversations(username):
    limit = request.args.get('limit', 100, type=int)
    offset = request.args.get('offset', 0, type=int)
    conversations = UserConversationMgr.get_user_conversations(username, limit=limit, offset=offset)
    count = UserConversationMgr.count_user_conversations(username)
    return success_response({"data": conversations, "total": count})


@admin_bp.route('/users/<username>/conversations/<conversation_id>', methods=['GET'])
@handle_exceptions
def get_user_conversation_detail(username, conversation_id):
    detail = UserConversationMgr.get_user_conversation_detail(username, conversation_id)
    return success_response(detail)


@admin_bp.route('/users/<username>/conversations/export', methods=['GET'])
@handle_exceptions
def export_user_conversations(username):
    dataset = UserConversationMgr.export_user_conversations_dataset(username)
    return success_response({"data": dataset, "total": len(dataset)})


@admin_bp.route('/conversation-feedback', methods=['GET'])
@handle_exceptions
def list_conversation_feedback():
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    feedback_type = request.args.get('feedback_type', '')
    keywords = request.args.get('keywords', '')
    result = ConversationFeedbackMgr.list_feedback(
        page=page,
        page_size=page_size,
        feedback_type=feedback_type,
        keywords=keywords,
    )
    return success_response(result)


# ============ Activity Statistics ============

@admin_bp.route('/activity/teams', methods=['GET'])
@handle_exceptions
def list_team_activity():
    return success_response(ActivityMgr.list_team_activity())


@admin_bp.route('/activity/teams/<tenant_id>/users', methods=['GET'])
@handle_exceptions
def get_team_user_activity(tenant_id):
    return success_response(ActivityMgr.get_team_user_activity(tenant_id))


@admin_bp.route('/activity/teams/<tenant_id>/users/<user_id>/detail', methods=['GET'])
@handle_exceptions
def get_team_user_activity_detail(tenant_id, user_id):
    return success_response(ActivityMgr.get_team_user_activity_detail(tenant_id, user_id))


# ============ Role Management ============

@admin_bp.route('/roles', methods=['GET'])
@handle_exceptions
def list_roles():
    roles = RoleMgr.list_roles()
    return success_response(roles)


@admin_bp.route('/roles/<role_name>/permission', methods=['GET'])
@handle_exceptions
def get_role_permission(role_name):
    permission = RoleMgr.get_role_permission(role_name)
    return success_response(permission)


@admin_bp.route('/roles', methods=['POST'])
@handle_exceptions
def create_role():
    data = request.get_json()
    role_name = data.get('role_name', '')
    description = data.get('description', '')
    result = RoleMgr.create_role(role_name, description)
    return success_response(result)


@admin_bp.route('/roles/<role_name>', methods=['PUT'])
@handle_exceptions
def update_role(role_name):
    data = request.get_json()
    description = data.get('description', '')
    result = RoleMgr.update_role_description(role_name, description)
    return success_response(result)


@admin_bp.route('/roles/<role_name>', methods=['DELETE'])
@handle_exceptions
def delete_role(role_name):
    result = RoleMgr.delete_role(role_name)
    return success_response(result)


@admin_bp.route('/roles/<role_name>/permission', methods=['POST'])
@handle_exceptions
def grant_role_permission(role_name):
    data = request.get_json()
    actions = data.get('actions', [])
    resource = data.get('resource', '')
    result = RoleMgr.grant_role_permission(role_name, actions, resource)
    return success_response(result)


@admin_bp.route('/roles/<role_name>/permission', methods=['DELETE'])
@handle_exceptions
def revoke_role_permission(role_name):
    data = request.get_json()
    actions = data.get('actions', [])
    resource = data.get('resource', '')
    result = RoleMgr.revoke_role_permission(role_name, actions, resource)
    return success_response(result)


# ============ Service Management ============

@admin_bp.route('/services', methods=['GET'])
@handle_exceptions
def list_services():
    services = ServiceMgr.get_all_services()
    return success_response(services)


@admin_bp.route('/services/<int:service_id>', methods=['GET'])
@handle_exceptions
def get_service(service_id):
    detail = ServiceMgr.get_service_details(service_id)
    return success_response(detail)


# ============ LLM Model Management ============

@admin_bp.route('/llms', methods=['GET'])
@handle_exceptions
def list_llms():
    llms = AdminLLMMgr.list_llms()
    return success_response(llms)


@admin_bp.route('/llms/<llm_id>', methods=['GET'])
@handle_exceptions
def get_llm(llm_id):
    llm = AdminLLMMgr.get_llm(llm_id)
    return success_response(llm)


@admin_bp.route('/llms', methods=['POST'])
@handle_exceptions
def add_llm():
    data = request.get_json()
    factory = data.get('factory', '')
    model_type = data.get('model_type', '')
    model_name = data.get('model_name', '')
    api_key = data.get('api_key', '')
    base_url = data.get('base_url', '')
    max_tokens = data.get('max_tokens', 4096)
    result = AdminLLMMgr.add_llm(factory, model_type, model_name, api_key, base_url, max_tokens)
    return success_response(result)


@admin_bp.route('/llms/<llm_id>', methods=['PUT'])
@handle_exceptions
def update_llm(llm_id):
    data = request.get_json()
    factory = data.get('factory', '')
    model_type = data.get('model_type', '')
    model_name = data.get('model_name', '')
    api_key = data.get('api_key', '')
    base_url = data.get('base_url', '')
    max_tokens = data.get('max_tokens', 4096)
    result = AdminLLMMgr.update_llm(llm_id, factory, model_type, model_name, api_key, base_url, max_tokens)
    return success_response(result)


@admin_bp.route('/llms/<llm_id>', methods=['DELETE'])
@handle_exceptions
def delete_llm(llm_id):
    AdminLLMMgr.delete_llm(llm_id)
    return success_response({"deleted": True})


@admin_bp.route('/llms/<llm_id>/toggle', methods=['PUT'])
@handle_exceptions
def toggle_llm_status(llm_id):
    result = AdminLLMMgr.toggle_status(llm_id)
    return success_response(result)


@admin_bp.route('/llms/test', methods=['POST'])
@handle_exceptions
def test_llm():
    data = request.get_json()
    factory = data.get('factory', '')
    model_type = data.get('model_type', '')
    model_name = data.get('model_name', '')
    api_key = data.get('api_key', '')
    base_url = data.get('base_url', '')
    max_tokens = data.get('max_tokens', 4096)
    result = AdminLLMMgr.test_llm(factory, model_type, model_name, api_key, base_url, max_tokens)
    return success_response(result)


@admin_bp.route('/llms/<llm_id>/distribute', methods=['POST'])
@handle_exceptions
def distribute_llm(llm_id):
    result = AdminLLMMgr.distribute_to_all_users(llm_id)
    return success_response(result)


@admin_bp.route('/llms/<llm_id>/distribute_status', methods=['GET'])
@handle_exceptions
def get_distribute_status(llm_id):
    result = AdminLLMMgr.get_distribute_status(llm_id)
    return success_response(result)


# ============ Knowledgebase Management ============

@admin_bp.route('/kb/list', methods=['POST'])
@handle_exceptions
def list_kb():
    """List all knowledge bases across all tenants."""
    args = request.args
    keywords = args.get("keywords", "")
    page = int(args.get("page", 1))
    page_size = int(args.get("page_size", 20))
    orderby = args.get("orderby", "create_time")
    desc = args.get("desc", "true").lower() != "false"

    result = KnowledgebaseMgr.list_all_kb(keywords, page, page_size, orderby, desc)
    return success_response(result)


@admin_bp.route('/kb/update_permission', methods=['POST'])
@handle_exceptions
def update_kb_permission():
    """Update the permission of a knowledge base."""
    data = request.get_json()
    kb_id = data.get('kb_id', '')
    permission = data.get('permission', '')

    if not kb_id:
        return error_response("kb_id is required", code=400)
    if not permission:
        return error_response("permission is required", code=400)

    result = KnowledgebaseMgr.update_kb_permission(kb_id, permission)
    return success_response(result)


# ============ Document Management ============

@admin_bp.route('/document/list_by_kb', methods=['POST'])
@handle_exceptions
def list_document_by_kb():
    """List all documents in a knowledge base."""
    import logging
    logger = logging.getLogger(__name__)

    args = request.args
    json_data = request.get_json(silent=True) or {}

    kb_id = args.get("kb_id") or json_data.get("kb_id")
    page = int(args.get("page") or json_data.get("page", 1))
    page_size = int(args.get("page_size") or json_data.get("page_size", 20))
    keywords = args.get("keywords") or json_data.get("keywords", "")
    orderby = args.get("orderby") or json_data.get("orderby", "create_time")
    desc_str = args.get("desc") or json_data.get("desc", "true")
    desc = str(desc_str).lower() != "false"

    if not kb_id:
        return error_response("kb_id is required", code=400)

    logger.info(f"Listing documents for kb_id={kb_id}, page={page}, page_size={page_size}")
    result = DocumentMgr.list_by_kb_id(kb_id, page, page_size, orderby, desc, keywords)
    return success_response(result)


@admin_bp.route('/document/download/<kb_id>', methods=['GET'])
@handle_exceptions
def download_document_by_kb(kb_id):
    """Download all documents in a knowledge base as a ZIP."""
    import logging
    logger = logging.getLogger(__name__)
    import io
    import zipfile
    import re
    from urllib.parse import quote
    from common import settings
    from api.db.db_models import Document
    from api.db.services.knowledgebase_service import KnowledgebaseService

    if not kb_id:
        return error_response("kb_id is required", code=400)

    logger.info(f"Downloading documents for kb_id={kb_id}")
    docs = list(Document.select().where(Document.kb_id == kb_id))

    if not docs:
        return error_response("No documents found in this knowledge base", code=404)

    zip_buffer = io.BytesIO()
    success_count = 0
    fail_count = 0
    used_names = set()

    def safe_filename(name):
        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name or "document")

    def unique_zip_name(name):
        safe_name = safe_filename(name)
        if safe_name not in used_names:
            used_names.add(safe_name)
            return safe_name
        stem, dot, suffix = safe_name.rpartition(".")
        stem = stem if dot else safe_name
        suffix = f".{suffix}" if dot else ""
        idx = 2
        while f"{stem} ({idx}){suffix}" in used_names:
            idx += 1
        candidate = f"{stem} ({idx}){suffix}"
        used_names.add(candidate)
        return candidate

    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for doc in docs:
            doc_id = doc.id
            doc_name = _resolve_admin_download_filename(doc) or f"{doc_id}.bin"
            try:
                bucket, location = _resolve_admin_download_storage(doc)
                logger.info(f"Found storage for doc {doc_id}: bucket={bucket}, location={location}")
                blob = settings.STORAGE_IMPL.get(bucket, location)
                zipf.writestr(unique_zip_name(doc_name), blob)
                success_count += 1
            except Exception as e:
                logger.error(f"Failed to include file {doc_id} ({doc_name}): {e}")
                import traceback
                logger.error(traceback.format_exc())
                fail_count += 1

    logger.info(f"Download complete: {success_count} success, {fail_count} failed")

    if success_count == 0:
        return error_response("No files could be retrieved from storage", code=404)

    zip_buffer.seek(0)

    # Get KB name for filename
    e, kb = KnowledgebaseService.get_by_id(kb_id)
    kb_name = kb.name if e else kb_id
    safe_kb_name = re.sub(r'[<>:"/\\|?*]', '_', kb_name)

    from flask import make_response
    response = make_response(zip_buffer.getvalue())
    response.headers.set("Content-Type", "application/zip")
    response.headers.set("Content-Disposition",
                        f"attachment; filename*=UTF-8''{quote(safe_kb_name + '_files.zip')}")
    return response


@admin_bp.route('/document/download_file/<doc_id>', methods=['GET'])
@handle_exceptions
def download_single_document(doc_id):
    """Download a single document by doc_id."""
    import logging
    logger = logging.getLogger(__name__)
    import mimetypes
    import re
    from urllib.parse import quote
    from common import settings
    from api.db.db_models import Document

    logger.info(f"Downloading single document: doc_id={doc_id}")

    # Get document info
    doc = Document.get_or_none(Document.id == doc_id)
    if not doc:
        return error_response("Document not found", code=404)

    doc_name = _resolve_admin_download_filename(doc) or f"{doc_id}.bin"

    try:
        bucket, location = _resolve_admin_download_storage(doc)
        logger.info(f"Found storage for doc {doc_id}: bucket={bucket}, location={location}")
        blob = settings.STORAGE_IMPL.get(bucket, location)

        from flask import make_response
        response = make_response(blob)
        safe_doc_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', doc_name)
        content_type = mimetypes.guess_type(doc_name)[0] or "application/octet-stream"
        response.headers.set("Content-Type", content_type)
        response.headers.set("Content-Disposition",
                            f"attachment; filename*=UTF-8''{quote(safe_doc_name)}")
        return response
    except Exception as e:
        logger.error(f"Failed to download document {doc_id}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return error_response(f"Failed to download: {str(e)}", code=500)
