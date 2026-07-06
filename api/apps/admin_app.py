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
import functools
import logging
import re

from quart import request

from api.apps import login_required, current_user, login_user, logout_user
from api.db import UserTenantRole
from api.db.db_models import User
from api.db.services.user_service import UserService
from api.utils.api_utils import (
    get_data_error_result,
    get_json_result,
    server_error_response,
    validate_request,
)
from common.misc_utils import get_uuid
from common import settings


@manager.route("/login", methods=["POST"])  # noqa: F821
async def admin_login():
    """Admin login endpoint. Requires is_superuser=True."""
    json_body = await request.json
    if not json_body:
        return get_data_error_result(message="Unauthorized!")

    email = json_body.get("email", "")
    users = UserService.query(email=email)
    if not users:
        return get_data_error_result(message=f"Email: {email} is not registered!")

    password = json_body.get("password")
    try:
        from api.utils.crypt import decrypt
        password = decrypt(password)
    except BaseException:
        return get_data_error_result(message="Fail to decrypt password")

    user = UserService.query_user(email, password)
    if not user:
        return get_data_error_result(message="Email and password do not match!")

    if not user.is_superuser:
        return get_data_error_result(message="Only administrators can access this page!")

    user.access_token = get_uuid()
    login_user(user)
    return get_json_result(data={"id": user.id, "email": user.email, "is_superuser": user.is_superuser})


@manager.route("/logout", methods=["POST"])  # noqa: F821
async def admin_logout():
    """Admin logout endpoint."""
    logout_user()
    return get_json_result(data=True)


def admin_required(f):
    """Require the user to be a superuser (admin) to access this endpoint."""
    @functools.wraps(f)
    async def wrapper(*args, **kwargs):
        if not getattr(current_user, 'is_superuser', False):
            return get_data_error_result(message="Only administrators can perform this operation.")
        return await f(*args, **kwargs)
    return wrapper


@manager.route("/users", methods=["POST"])  # noqa: F821
@login_required
@admin_required
@validate_request("username", "nickname", "password")
async def admin_create_user():
    """Create a new user account. Admin only.

    The role must be either a regular user or a department manager.
    """
    req = await request.json or {}
    email = req.get("username", "").strip().lower()
    nickname = req.get("nickname", "").strip()
    password = req.get("password", "")
    role = req.get("role") or "user"

    # Validate email format
    if not re.match(r"^[\w\._-]+@([\w_-]+\.)+[\w-]{2,}$", email):
        return get_data_error_result(message=f"Invalid email address: {email}")
    if not nickname:
        return get_data_error_result(message="Nickname is required")
    if role not in ("user", "department_manager"):
        return get_data_error_result(message="Role must be user or department_manager")

    # Check if email already exists
    if UserService.query(email=email):
        return get_data_error_result(message=f"Email: {email} has already registered!")

    user_id = get_uuid()

    from common import settings
    from api.db.services.user_service import TenantService, UserTenantService
    from api.db.db_models import File
    from api.db import FileType
    from api.db.services.llm_service import LLMService, get_init_tenant_llm
    from api.db.services.tenant_llm_service import TenantLLMService
    from api.db.services.file_service import FileService

    # Department managers get their own tenant/team. Regular users only get a
    # login account until they are invited into a team.
    user_info = {
        "access_token": get_uuid(),
        "email": email,
        "nickname": nickname,
        "password": password,
        "login_channel": "admin_created",
        "last_login_time": "",
        "is_superuser": False,
        "role": role,
    }

    try:
        users = _user_register_for_admin(user_id, user_info)
        if not users:
            raise Exception(f"Failed to create user {email}")

        # Distribute admin-configured models to the new user
        try:
            from api.db.services.admin_llm_distribute_service import distribute_all_models_to_user
            distribute_all_models_to_user(user_id)
        except Exception:
            logging.warning(f"Failed to distribute admin models to new user {user_id}")

        return get_json_result(data={"id": user_id, "email": email})
    except Exception as e:
        logging.exception(e)
        return server_error_response(e)


@manager.route("/services", methods=["GET"])  # noqa: F821
@login_required
@admin_required
async def admin_list_services():
    """List all system services and their health status. Admin only."""
    from api.utils.health_utils import (
        check_db, check_redis, check_doc_engine, check_storage,
        check_ragflow_server_alive, check_task_executor_alive,
        check_minio_alive,
    )

    def _svc(name, ok, meta=None):
        return {
            "service_name": name,
            "status": "alive" if ok else "down",
            "message": meta or {},
        }

    services = []

    db_ok, db_meta = check_db()
    services.append(_svc("db", db_ok, db_meta))

    redis_ok, redis_meta = check_redis()
    services.append(_svc("redis", redis_ok, redis_meta))

    doc_ok, doc_meta = check_doc_engine()
    services.append(_svc("doc_engine", doc_ok, doc_meta))

    storage_ok, storage_meta = check_storage()
    services.append(_svc("storage", storage_ok, storage_meta))

    server_meta = check_ragflow_server_alive()
    services.append(_svc("ragflow_server", server_meta.get("status") == "alive", server_meta))

    minio_meta = check_minio_alive()
    services.append(_svc("minio", minio_meta.get("status") == "alive", minio_meta))

    executor_meta = check_task_executor_alive()
    services.append(_svc("task_executor", executor_meta.get("status") == "alive", executor_meta))

    return get_json_result(data=services)


@manager.route("/version", methods=["GET"])  # noqa: F821
@login_required
@admin_required
async def admin_version():
    """Get RAGFlow version. Admin only."""
    from common.versions import get_ragflow_version
    return get_json_result(data=get_ragflow_version())


def _user_register_for_admin(user_id, user):
    """Create a user and their associated tenant (if department_manager role).
    Adapted from user_app.user_register for admin-initiated user creation.
    """
    from common import settings
    from api.db.db_models import DB, User, UserTenant, Tenant
    from api.db.services.user_service import TenantService, UserTenantService
    from api.db.services.file_service import FileService
    from api.db.services.llm_service import get_init_tenant_llm
    from api.db.services.tenant_llm_service import TenantLLMService
    from api.db import FileType

    user["id"] = user_id

    role = user.get("role", "department_manager")
    is_department_manager = role == "department_manager"

    if is_department_manager:
        tenant = {
            "id": user_id,
            "name": user["nickname"] + "'s Team",
            "llm_id": settings.CHAT_MDL,
            "embd_id": settings.EMBEDDING_MDL,
            "asr_id": settings.ASR_MDL,
            "parser_ids": settings.PARSERS,
            "img2txt_id": settings.IMAGE2TEXT_MDL,
            "rerank_id": settings.RERANK_MDL,
        }

    usr_tenant = {
        "tenant_id": user_id,
        "user_id": user_id,
        "invited_by": user_id,
        "role": UserTenantRole.OWNER.value,
    }

    file_id = get_uuid()
    file = {
        "id": file_id,
        "parent_id": file_id,
        "tenant_id": user_id,
        "created_by": user_id,
        "name": "/",
        "type": FileType.FOLDER.value,
        "size": 0,
        "location": "",
    }

    tenant_llm = get_init_tenant_llm(user_id)

    if not UserService.save(**user):
        return None

    if is_department_manager:
        TenantService.insert(**tenant)
        UserTenantService.insert(**usr_tenant)
        TenantLLMService.insert_many(tenant_llm)
        FileService.insert(file)

    return UserService.query(email=user["email"])
