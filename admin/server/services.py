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
import logging
import re
import json
from datetime import datetime
from pathlib import Path
import requests
from peewee import fn
from werkzeug.security import check_password_hash
from common.constants import ActiveEnum, LLMType, StatusEnum
from api.db import UserTenantRole
from api.db.services import UserService
from api.db.db_models import DB, Conversation, ConversationActivity, ConversationFeedback, Dialog, AdminLLM, TenantLLM, LLM, Document, User, Tenant, UserTenant, UserModelUsage
from api.db.joint_services.user_account_service import create_new_user, delete_user_data
from api.db.services.canvas_service import UserCanvasService
from api.db.services.file_service import FileService
from api.db.services.user_service import TenantService
from api.db.services.knowledgebase_service import KnowledgebaseService
from api.db.services.user_login_history_service import UserLoginHistoryService
from api.db.services.user_model_usage_service import UserModelUsageService
from api.utils.crypt import decrypt
from api.utils import health_utils

from api.common.exceptions import AdminException, UserAlreadyExistsError, UserNotFoundError
from common.misc_utils import get_uuid
from common.time_utils import current_timestamp, datetime_format
from api.db.services.admin_llm_distribute_service import (
    distribute_model_to_all_active_users,
    get_model_distribute_status,
    remove_distributed_model,
    set_distributed_model_status,
    sync_distributed_model,
)
from config import SERVICE_CONFIGS

DOC_GEN_TYPE_NAMES = {
    "a1": "产品开发建议书",
    "a2-1": "市场调研报告",
    "a2-2": "整车技术路线与初步方案",
    "a3": "项目策划书",
    "a4": "初版质量目标",
    "a5": "设计任务联系单",
    "a6": "整车性能目标（VTS）冻结",
    "a7": "工艺同步开发工艺方案报告",
    "a8": "试验任务书",
    "a9": "生产准备门工作总结",
    "a10": "项目预算执行报告",
    "a11": "商业化成功评价",
}


class UserMgr:
    # Role constants
    ROLE_ADMIN = "admin"
    ROLE_DEPARTMENT_MANAGER = "department_manager"
    ROLE_USER = "user"

    # All available roles for creation
    AVAILABLE_ROLES = [ROLE_DEPARTMENT_MANAGER, ROLE_USER]

    @classmethod
    def get_all_users(cls):
        users = UserService.get_all_users()
        result = []
        for user in users:
            result.append({
                'email': user.email,
                'nickname': user.nickname,
                'create_date': user.create_date,
                'is_active': user.is_active,
                'is_superuser': user.is_superuser,
                'role': cls._determine_user_role(user),
            })
        return result

    @classmethod
    def _determine_user_role(cls, user):
        """
        Determine user role.
        Note: In this simplified version:
        - is_superuser=True -> admin (not creatable, only for system default admin)
        - is_superuser=False -> user or department_manager (from role field)
        """
        if user.is_superuser:
            return "admin"
        # Read real role from user.role field
        role = getattr(user, 'role', None)
        if role in cls.AVAILABLE_ROLES:
            return role
        return cls.ROLE_USER

    @classmethod
    def get_user_details(cls, username):
        # use email to query
        users = UserService.query_user_by_email(username)
        result = []
        for user in users:
            result.append({
                'avatar': user.avatar,
                'email': user.email,
                'language': user.language,
                'last_login_time': user.last_login_time,
                'is_active': user.is_active,
                'is_anonymous': user.is_anonymous,
                'login_channel': user.login_channel,
                'status': user.status,
                'is_superuser': user.is_superuser,
                'role': cls._determine_user_role(user),
                'create_date': user.create_date,
                'update_date': user.update_date
            })
        return result

    @classmethod
    def create_user(cls, username, nickname, password, role="user") -> dict:
        username = (username or "").strip().lower()
        nickname = (nickname or "").strip()

        # Validate the email address
        if not re.match(r"^[\w\._-]+@([\w_-]+\.)+[\w-]{2,}$", username):
            raise AdminException(f"Invalid email address: {username}!")
        if not nickname:
            raise AdminException("Nickname is required!")
        # Check if the email address is already used
        if UserService.query(email=username):
            raise UserAlreadyExistsError(username)

        # Validate role
        if role not in cls.AVAILABLE_ROLES:
            raise AdminException(f"Invalid role: {role}. Available roles: {cls.AVAILABLE_ROLES}")

        # Construct user info data
        # Only admin has is_superuser=True, others have is_superuser=False
        is_superuser = (role == cls.ROLE_ADMIN)

        user_info_dict = {
            "email": username,
            "nickname": nickname,
            "password": decrypt(password),
            "login_channel": "password",
            "is_superuser": is_superuser,
            "role": role,
        }
        return create_new_user(user_info_dict)

    @classmethod
    def delete_user(cls, username):
        # use email to delete
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        if len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        usr = user_list[0]
        return delete_user_data(usr.id)

    @classmethod
    def update_user_password(cls, username, new_password) -> str:
        # use email to find user. check exist and unique.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        # check new_password different from old.
        usr = user_list[0]
        psw = decrypt(new_password)
        if check_password_hash(usr.password, psw):
            return "Same password, no need to update!"
        # update password
        UserService.update_user_password(usr.id, psw)
        return "Password updated successfully!"

    @classmethod
    def update_user_activate_status(cls, username, activate_status: str):
        # use email to find user. check exist and unique.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        # check activate status different from new
        usr = user_list[0]
        # format activate_status before handle
        _activate_status = activate_status.lower()
        target_status = {
            'on': ActiveEnum.ACTIVE.value,
            'off': ActiveEnum.INACTIVE.value,
        }.get(_activate_status)
        if not target_status:
            raise AdminException(f"Invalid activate_status: {activate_status}")
        if target_status == usr.is_active:
            return f"User activate status is already {_activate_status}!"
        # update is_active
        UserService.update_user(usr.id, {"is_active": target_status})
        return f"Turn {_activate_status} user activate status successfully!"

    @classmethod
    def update_user_role(cls, username, new_role: str) -> dict:
        """
        Update user's role.
        Only admin can update user role.
        """
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        if len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")

        if new_role not in cls.AVAILABLE_ROLES:
            raise AdminException(f"Invalid role: {new_role}. Available roles: {cls.AVAILABLE_ROLES}")

        usr = user_list[0]

        # Only admin has is_superuser=True
        is_superuser = (new_role == cls.ROLE_ADMIN)
        UserService.update_user(usr.id, {"is_superuser": is_superuser})

        return {"success": True, "message": f"User role updated to {new_role} successfully!"}


class UserServiceMgr:

    @staticmethod
    def get_user_datasets(username):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        # find tenants
        usr = user_list[0]
        tenants = TenantService.get_joined_tenants_by_user_id(usr.id)
        tenant_ids = [m["tenant_id"] for m in tenants]
        # filter permitted kb and owned kb
        return KnowledgebaseService.get_all_kb_by_tenant_ids(tenant_ids, usr.id)

    @staticmethod
    def get_user_agents(username):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        # find tenants
        usr = user_list[0]
        tenants = TenantService.get_joined_tenants_by_user_id(usr.id)
        tenant_ids = [m["tenant_id"] for m in tenants]
        # filter permitted agents and owned agents
        res = UserCanvasService.get_all_agents_by_tenant_ids(tenant_ids, usr.id)
        return [{
            'title': r['title'],
            'permission': r['permission'],
            'canvas_category': r['canvas_category'].split('_')[0],
            'avatar': r['avatar']
        } for r in res]


class UserLoginHistoryMgr:
    @staticmethod
    def get_user_login_history(username, limit=100, offset=0):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        usr = user_list[0]
        login_history = UserLoginHistoryService.get_user_login_history(usr.id, limit=limit, offset=offset)
        return [{
            'login_time': record.login_time.isoformat() if record.login_time else None,
            'login_channel': record.login_channel,
            'ip_address': record.ip_address,
            'user_agent': record.user_agent
        } for record in login_history]

    @staticmethod
    def count_user_login_history(username):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        usr = user_list[0]
        return UserLoginHistoryService.count_user_login_history(usr.id)


class UserModelUsageMgr:
    @staticmethod
    def get_user_model_usage(username, limit=100, offset=0):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        usr = user_list[0]
        model_usage = UserModelUsageService.get_user_model_usage(usr.id, limit=limit, offset=offset)
        return [{
            'model_name': record.model_name,
            'model_type': record.model_type,
            'used_tokens': record.used_tokens,
            'call_time': record.call_time.isoformat() if record.call_time else None,
            'dialog_id': record.dialog_id,
            'kb_id': record.kb_id
        } for record in model_usage]

    @staticmethod
    def count_user_model_usage(username):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        usr = user_list[0]
        return UserModelUsageService.count_user_model_usage(usr.id)

    @staticmethod
    def get_user_model_usage_summary(username):
        # use email to find user.
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")
        usr = user_list[0]
        summary = UserModelUsageService.get_user_model_usage_summary(usr.id)
        return summary


class UserConversationMgr:
    @staticmethod
    def get_user_conversations(username, limit=100, offset=0):
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")

        usr = user_list[0]

        with DB.connection_context():
            conversations = (
                Conversation.select()
                .where(Conversation.user_id == usr.id)
                .order_by(Conversation.create_time.desc())
                .limit(limit)
                .offset(offset)
            )
            conversations = list(conversations)

            dialog_ids = {c.dialog_id for c in conversations if c.dialog_id}
            dialog_name_map = {}
            if dialog_ids:
                dialogs = Dialog.select(Dialog.id, Dialog.name).where(Dialog.id.in_(list(dialog_ids)))
                dialog_name_map = {d.id: d.name for d in dialogs}

        def _summarize(conv: Conversation):
            msg_list = conv.message or []
            last_role = None
            last_content = None
            user_rounds = 0

            if isinstance(msg_list, list):
                user_rounds = sum(1 for m in msg_list if isinstance(m, dict) and m.get("role") == "user")
                for m in reversed(msg_list):
                    if not isinstance(m, dict):
                        continue
                    role = m.get("role")
                    if role in {"user", "assistant"}:
                        last_role = role
                        content = m.get("content")
                        if isinstance(content, str):
                            last_content = content.strip()
                        else:
                            last_content = str(content) if content is not None else None
                        break

            if isinstance(last_content, str) and len(last_content) > 200:
                last_content = last_content[:200] + "..."

            return {
                "conversation_id": conv.id,
                "dialog_id": conv.dialog_id,
                "dialog_name": dialog_name_map.get(conv.dialog_id, None),
                "conversation_name": conv.name,
                "rounds": user_rounds,
                "last_role": last_role,
                "last_content": last_content,
                "create_date": conv.create_date.isoformat() if conv.create_date else None,
                "update_date": conv.update_date.isoformat() if conv.update_date else None,
            }

        return [_summarize(c) for c in conversations]

    @staticmethod
    def count_user_conversations(username):
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")

        usr = user_list[0]
        with DB.connection_context():
            return Conversation.select().where(Conversation.user_id == usr.id).count()

    @staticmethod
    def get_user_conversation_detail(username, conversation_id: str):
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")

        usr = user_list[0]
        with DB.connection_context():
            conv = (
                Conversation.select()
                .where((Conversation.id == conversation_id) & (Conversation.user_id == usr.id))
                .first()
            )
            if not conv:
                raise AdminException("Conversation not found", 404)

            data = conv.to_dict()
            data["create_date"] = conv.create_date.isoformat() if conv.create_date else None
            data["update_date"] = conv.update_date.isoformat() if conv.update_date else None
            return data

    @staticmethod
    def export_user_conversations_dataset(username):
        user_list = UserService.query_user_by_email(username)
        if not user_list:
            raise UserNotFoundError(username)
        elif len(user_list) > 1:
            raise AdminException(f"Exist more than 1 user: {username}!")

        usr = user_list[0]
        with DB.connection_context():
            conversations = (
                Conversation.select()
                .where(Conversation.user_id == usr.id)
                .order_by(Conversation.create_time.asc())
            )
            conversations = list(conversations)

            dialog_ids = {c.dialog_id for c in conversations if c.dialog_id}
            dialog_prologue_map = {}
            if dialog_ids:
                dialogs = Dialog.select(Dialog.id, Dialog.prompt_config).where(Dialog.id.in_(list(dialog_ids)))
                for d in dialogs:
                    prologue = None
                    try:
                        prologue = (d.prompt_config or {}).get("prologue")
                    except Exception:
                        prologue = None
                    if isinstance(prologue, str):
                        dialog_prologue_map[d.id] = prologue.strip()

        known_default_prologues = {
            "Hi! I'm your assistant. What can I do for you?",
            "你好！ 我是你的助理，有什么可以帮到你的吗？",
        }

        dataset = []
        for conv in conversations:
            msg_list = conv.message or []
            if not isinstance(msg_list, list):
                continue

            prologue = dialog_prologue_map.get(conv.dialog_id)
            if isinstance(prologue, str):
                prologue = prologue.strip()

            messages = []
            for m in msg_list:
                if not isinstance(m, dict):
                    continue
                role = m.get("role")
                if role == "system":
                    continue
                if role not in {"user", "assistant"}:
                    continue
                content = m.get("content")
                if content is None:
                    continue
                if isinstance(content, str):
                    content_str = content.strip()
                else:
                    content_str = json.dumps(content, ensure_ascii=False)
                if not content_str:
                    continue

                # Skip conversation prologue (the very first assistant message)
                if not messages and role == "assistant":
                    if prologue and content_str == prologue:
                        continue
                    if content_str in known_default_prologues:
                        continue

                messages.append({"role": role, "content": content_str})

            # Skip conversations that have no user question after filtering
            if not any(m.get("role") == "user" for m in messages):
                continue
            if len(messages) < 2:
                continue

            dataset.append({"messages": messages})

        return dataset


class ConversationFeedbackMgr:
    @staticmethod
    def list_feedback(page=1, page_size=20, feedback_type="", keywords=""):
        if not ConversationFeedback.table_exists():
            ConversationFeedback.create_table(safe=True)

        page = max(int(page or 1), 1)
        page_size = min(max(int(page_size or 20), 1), 200)
        feedback_type = (feedback_type or "").strip().lower()
        keywords = (keywords or "").strip()

        query = ConversationFeedback.select()
        if feedback_type == "up":
            query = query.where(ConversationFeedback.thumbup == True)
        elif feedback_type == "down":
            query = query.where(ConversationFeedback.thumbup == False)

        if keywords:
            pattern = f"%{keywords}%"
            query = query.where(
                (ConversationFeedback.user_email ** pattern)
                | (ConversationFeedback.user_nickname ** pattern)
                | (ConversationFeedback.dialog_name ** pattern)
                | (ConversationFeedback.conversation_name ** pattern)
                | (ConversationFeedback.question ** pattern)
                | (ConversationFeedback.answer ** pattern)
                | (ConversationFeedback.feedback ** pattern)
            )

        total = query.count()
        rows = (
            query
            .order_by(ConversationFeedback.update_time.desc(), ConversationFeedback.create_time.desc())
            .paginate(page, page_size)
        )
        return {"data": [row.to_dict() for row in rows], "total": total}


class ActivityMgr:
    @staticmethod
    def _ensure_tables():
        if not ConversationActivity.table_exists():
            ConversationActivity.create_table(safe=True)
        if not UserModelUsage.table_exists():
            UserModelUsage.create_table(safe=True)

    @staticmethod
    def _team_rows():
        return list(
            Tenant
            .select(
                Tenant.id.alias("tenant_id"),
                Tenant.name.alias("team_name"),
                User.id.alias("manager_id"),
                User.email.alias("manager_email"),
                User.nickname.alias("manager_nickname"),
            )
            .join(UserTenant, on=(Tenant.id == UserTenant.tenant_id))
            .join(User, on=(UserTenant.user_id == User.id))
            .where(
                (Tenant.status == StatusEnum.VALID.value)
                & (UserTenant.status == StatusEnum.VALID.value)
                & (UserTenant.role == UserTenantRole.OWNER.value)
                & (User.status == StatusEnum.VALID.value)
                & (User.is_superuser == False)
                & (User.role == UserMgr.ROLE_DEPARTMENT_MANAGER)
            )
            .order_by(Tenant.create_date.desc())
            .dicts()
        )

    @staticmethod
    def _member_rows(tenant_id: str):
        return list(
            User
            .select(
                User.id.alias("user_id"),
                User.email,
                User.nickname,
                User.role.alias("user_role"),
                UserTenant.role.alias("team_role"),
            )
            .join(UserTenant, on=(User.id == UserTenant.user_id))
            .where(
                (UserTenant.tenant_id == tenant_id)
                & (UserTenant.status == StatusEnum.VALID.value)
                & (User.status == StatusEnum.VALID.value)
                & (User.is_superuser == False)
            )
            .order_by(UserTenant.role.asc(), User.create_date.desc())
            .dicts()
        )

    @staticmethod
    def _usage_counts(user_ids: list[str]):
        if not user_ids:
            return {}
        rows = (
            UserModelUsage
            .select(
                UserModelUsage.user_id,
                fn.COUNT(UserModelUsage.id).alias("model_call_count"),
                fn.SUM(UserModelUsage.used_tokens).alias("total_tokens"),
            )
            .where(UserModelUsage.user_id.in_(user_ids))
            .group_by(UserModelUsage.user_id)
            .dicts()
        )
        return {
            row["user_id"]: {
                "model_call_count": int(row.get("model_call_count") or 0),
                "total_tokens": int(row.get("total_tokens") or 0),
            }
            for row in rows
        }

    @staticmethod
    def _qa_counts(user_ids: list[str]):
        if not user_ids:
            return {}
        rows = (
            ConversationActivity
            .select(
                ConversationActivity.user_id,
                fn.COUNT(ConversationActivity.id).alias("qa_count"),
            )
            .where(ConversationActivity.user_id.in_(user_ids))
            .group_by(ConversationActivity.user_id)
            .dicts()
        )
        return {
            row["user_id"]: int(row.get("qa_count") or 0)
            for row in rows
        }

    @staticmethod
    def _docgen_tasks():
        try:
            root_dir = Path(__file__).resolve().parents[2]
            store_file = root_dir / "doc_gen_new" / "output" / "tasks.json"
            if not store_file.exists():
                return []
            with open(store_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return []
            return [task for task in data.values() if isinstance(task, dict)]
        except Exception as e:
            logging.exception("Failed to load doc generation activity: %s", e)
            return []

    @classmethod
    def _docgen_counts(cls, user_ids: list[str]):
        if not user_ids:
            return {}
        user_id_set = set(user_ids)
        counts = {user_id: 0 for user_id in user_ids}
        for task in cls._docgen_tasks():
            user_id = task.get("user_id")
            if user_id in user_id_set:
                counts[user_id] = counts.get(user_id, 0) + 1
        return counts

    @staticmethod
    def _format_timestamp(ts):
        try:
            if not ts:
                return None
            return datetime.fromtimestamp(float(ts)).isoformat()
        except Exception:
            return None

    @classmethod
    def _user_docgen_tasks(cls, user_id: str, limit: int = 100):
        rows = []
        for task in cls._docgen_tasks():
            if task.get("user_id") != user_id:
                continue
            doc_type = task.get("doc_type", "")
            rows.append({
                "task_id": task.get("task_id", ""),
                "doc_type": doc_type,
                "doc_type_name": DOC_GEN_TYPE_NAMES.get(doc_type, doc_type),
                "topic": task.get("topic", ""),
                "status": task.get("status", ""),
                "progress": int(task.get("progress") or 0),
                "current_step": task.get("current_step", ""),
                "llm_id": task.get("llm_id", ""),
                "reference_names": task.get("reference_names") or [],
                "output_filename": task.get("output_filename", ""),
                "file_size": int(task.get("file_size") or 0),
                "error": task.get("error", ""),
                "created_at": cls._format_timestamp(task.get("created_timestamp")),
            })
        rows.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return rows[:limit]

    @staticmethod
    def _user_model_usage(user_id: str, limit: int = 100):
        rows = (
            UserModelUsage
            .select()
            .where(UserModelUsage.user_id == user_id)
            .order_by(UserModelUsage.call_time.desc())
            .limit(limit)
        )
        return [{
            "model_name": row.model_name,
            "model_type": row.model_type,
            "used_tokens": row.used_tokens,
            "call_time": row.call_time.isoformat() if row.call_time else None,
            "dialog_id": row.dialog_id,
            "kb_id": row.kb_id,
        } for row in rows]

    @staticmethod
    def _user_qa_records(user_id: str, limit: int = 100):
        rows = (
            ConversationActivity
            .select()
            .where(ConversationActivity.user_id == user_id)
            .order_by(ConversationActivity.activity_time.desc())
            .limit(limit)
        )
        return [{
            "id": row.id,
            "tenant_id": row.tenant_id,
            "dialog_id": row.dialog_id,
            "conversation_id": row.conversation_id,
            "message_id": row.message_id,
            "question": row.question,
            "activity_time": row.activity_time.isoformat() if row.activity_time else None,
        } for row in rows]

    @classmethod
    @DB.connection_context()
    def list_team_activity(cls):
        cls._ensure_tables()
        teams = cls._team_rows()
        result = []
        for team in teams:
            members = cls._member_rows(team["tenant_id"])
            user_ids = [member["user_id"] for member in members]
            usage_counts = cls._usage_counts(user_ids)
            qa_counts = cls._qa_counts(user_ids)
            docgen_counts = cls._docgen_counts(user_ids)
            result.append({
                **team,
                "member_count": len(members),
                "model_call_count": sum(item["model_call_count"] for item in usage_counts.values()),
                "total_tokens": sum(item["total_tokens"] for item in usage_counts.values()),
                "qa_count": sum(qa_counts.values()),
                "doc_gen_count": sum(docgen_counts.values()),
            })
        return result

    @classmethod
    @DB.connection_context()
    def get_team_user_activity(cls, tenant_id: str):
        cls._ensure_tables()
        team = (
            Tenant
            .select(Tenant)
            .join(UserTenant, on=(Tenant.id == UserTenant.tenant_id))
            .join(User, on=(UserTenant.user_id == User.id))
            .where(
                (Tenant.id == tenant_id)
                & (Tenant.status == StatusEnum.VALID.value)
                & (UserTenant.status == StatusEnum.VALID.value)
                & (UserTenant.role == UserTenantRole.OWNER.value)
                & (User.status == StatusEnum.VALID.value)
                & (User.is_superuser == False)
                & (User.role == UserMgr.ROLE_DEPARTMENT_MANAGER)
            )
            .first()
        )
        if not team:
            raise AdminException("Team not found", 404)

        members = cls._member_rows(tenant_id)
        user_ids = [member["user_id"] for member in members]
        usage_counts = cls._usage_counts(user_ids)
        qa_counts = cls._qa_counts(user_ids)
        docgen_counts = cls._docgen_counts(user_ids)

        users = []
        for member in members:
            usage = usage_counts.get(member["user_id"], {"model_call_count": 0, "total_tokens": 0})
            users.append({
                **member,
                "model_call_count": usage["model_call_count"],
                "total_tokens": usage["total_tokens"],
                "qa_count": qa_counts.get(member["user_id"], 0),
                "doc_gen_count": docgen_counts.get(member["user_id"], 0),
            })

        return {
            "tenant_id": team.id,
            "team_name": team.name,
            "users": users,
            "total": len(users),
        }

    @classmethod
    @DB.connection_context()
    def get_team_user_activity_detail(cls, tenant_id: str, user_id: str):
        cls._ensure_tables()
        members = cls._member_rows(tenant_id)
        member = next((item for item in members if item["user_id"] == user_id), None)
        if not member:
            raise AdminException("User not found in team", 404)

        usage_counts = cls._usage_counts([user_id]).get(user_id, {"model_call_count": 0, "total_tokens": 0})
        qa_count = cls._qa_counts([user_id]).get(user_id, 0)
        docgen_tasks = cls._user_docgen_tasks(user_id)

        email = member.get("email") or user_id
        conversations = UserConversationMgr.get_user_conversations(email, limit=100, offset=0)
        return {
            "user": {
                **member,
                "model_call_count": usage_counts["model_call_count"],
                "total_tokens": usage_counts["total_tokens"],
                "qa_count": qa_count,
                "doc_gen_count": len(docgen_tasks),
            },
            "model_usage": cls._user_model_usage(user_id),
            "qa_records": cls._user_qa_records(user_id),
            "conversations": conversations,
            "doc_gen_tasks": docgen_tasks,
        }


class ServiceMgr:

    @staticmethod
    def get_all_services():
        result = []
        configs = SERVICE_CONFIGS.configs
        for service_id, config in enumerate(configs):
            config_dict = config.to_dict()
            try:
                service_detail = ServiceMgr.get_service_details(service_id)
                if "status" in service_detail:
                    config_dict['status'] = service_detail['status']
                else:
                    config_dict['status'] = 'timeout'
            except Exception as e:
                logging.warning(f"Can't get service details, error: {e}")
                config_dict['status'] = 'timeout'
            if not config_dict['host']:
                config_dict['host'] = '-'
            if not config_dict['port']:
                config_dict['port'] = '-'
            result.append(config_dict)
        return result

    @staticmethod
    def get_services_by_type(service_type_str: str):
        raise AdminException("get_services_by_type: not implemented")

    @staticmethod
    def get_service_details(service_id: int):
        service_idx = int(service_id)
        configs = SERVICE_CONFIGS.configs
        if service_idx < 0 or service_idx >= len(configs):
            raise AdminException(f"invalid service_index: {service_idx}")

        service_config = configs[service_idx]
        service_info = {'name': service_config.name, 'detail_func_name': service_config.detail_func_name}

        detail_func = getattr(health_utils, service_info.get('detail_func_name'))
        res = detail_func()
        res.update({'service_name': service_info.get('name')})
        return res

    @staticmethod
    def shutdown_service(service_id: int):
        raise AdminException("shutdown_service: not implemented")

    @staticmethod
    def restart_service(service_id: int):
        raise AdminException("restart_service: not implemented")


class AdminLLMMgr:

    FACTORIES = ["tongyiqianwen", "ollama", "vllm", "gpushack"]
    MODEL_TYPES = ["llm", "embedding", "rerank"]

    @staticmethod
    def _normalize_factory(factory: str) -> str:
        return (factory or "").strip()

    @staticmethod
    def _normalize_model_type(model_type: str) -> str:
        return (model_type or "").strip().lower()

    @staticmethod
    def _normalize_model_name(model_name: str) -> str:
        return (model_name or "").strip()

    @staticmethod
    def _normalize_optional_text(value: str) -> str:
        return (value or "").strip()

    @staticmethod
    def _normalize_max_tokens(value, default: int = 4096) -> int:
        try:
            max_tokens = int(value)
        except (TypeError, ValueError):
            max_tokens = default
        return max(1, min(max_tokens, 1000000))

    @classmethod
    def _is_local_factory(cls, factory: str) -> bool:
        return factory in {"ollama", "vllm", "gpushack"}

    @classmethod
    def _ensure_table(cls):
        if not AdminLLM.table_exists():
            AdminLLM.create_table(safe=True)

    @classmethod
    @DB.connection_context()
    def list_llms(cls):
        cls._ensure_table()
        llms = AdminLLM.select().order_by(AdminLLM.create_date.desc())
        return [cls._to_dict(llm) for llm in llms]

    @classmethod
    @DB.connection_context()
    def get_llm(cls, llm_id: str):
        cls._ensure_table()
        try:
            llm = AdminLLM.get(AdminLLM.id == llm_id)
            return cls._to_dict(llm)
        except Exception:
            raise AdminException(f"LLM not found: {llm_id}")

    @classmethod
    @DB.connection_context()
    def add_llm(cls, factory: str, model_type: str, model_name: str, api_key: str, base_url: str, max_tokens: int):
        factory = cls._normalize_factory(factory)
        model_type = cls._normalize_model_type(model_type)
        model_name = cls._normalize_model_name(model_name)
        api_key = cls._normalize_optional_text(api_key)
        base_url = cls._normalize_optional_text(base_url)
        max_tokens = cls._normalize_max_tokens(max_tokens)
        if factory not in cls.FACTORIES:
            raise AdminException(f"Invalid factory: {factory}. Available: {cls.FACTORIES}")
        if model_type not in cls.MODEL_TYPES:
            raise AdminException(f"Invalid model_type: {model_type}. Available: {cls.MODEL_TYPES}")
        if not model_name:
            raise AdminException("model_name is required")
        if factory == "tongyiqianwen" and not api_key:
            raise AdminException("Tongyi-Qianwen requires an API key")
        if cls._is_local_factory(factory) and not base_url:
            raise AdminException("Local deployment requires a base_url")

        cls._ensure_table()

        existing = AdminLLM.select().where(
            (AdminLLM.factory == factory) & (AdminLLM.model_type == model_type) & (AdminLLM.model_name == model_name)
        )
        if existing.exists():
            raise AdminException(f"Model {factory}/{model_name} already exists")

        llm_id = get_uuid()
        now_ts = current_timestamp()
        now_dt = datetime_format(datetime.now())
        AdminLLM.create(
            id=llm_id,
            factory=factory,
            model_type=model_type,
            model_name=model_name,
            api_key=api_key or None,
            base_url=base_url or None,
            max_tokens=max_tokens,
            status="1",
            create_time=now_ts,
            create_date=now_dt,
            update_time=now_ts,
            update_date=now_dt,
        )
        return cls.get_llm(llm_id)

    @classmethod
    @DB.connection_context()
    def update_llm(cls, llm_id: str, factory: str, model_type: str, model_name: str, api_key: str, base_url: str, max_tokens: int):
        cls._ensure_table()
        try:
            llm = AdminLLM.get(AdminLLM.id == llm_id)
        except Exception:
            raise AdminException(f"LLM not found: {llm_id}")

        factory = cls._normalize_factory(factory)
        model_type = cls._normalize_model_type(model_type)
        model_name = cls._normalize_model_name(model_name)
        api_key = cls._normalize_optional_text(api_key)
        base_url = cls._normalize_optional_text(base_url)
        max_tokens = cls._normalize_max_tokens(max_tokens)
        previous_factory = llm.factory
        previous_model_type = llm.model_type
        previous_model_name = llm.model_name

        if factory not in cls.FACTORIES:
            raise AdminException(f"Invalid factory: {factory}. Available: {cls.FACTORIES}")
        if model_type not in cls.MODEL_TYPES:
            raise AdminException(f"Invalid model_type: {model_type}. Available: {cls.MODEL_TYPES}")
        if not model_name:
            raise AdminException("model_name is required")
        duplicate = AdminLLM.select().where(
            (AdminLLM.id != llm_id)
            & (AdminLLM.factory == factory)
            & (AdminLLM.model_type == model_type)
            & (AdminLLM.model_name == model_name)
        )
        if duplicate.exists():
            raise AdminException(f"Model {factory}/{model_name} already exists")
        if factory == "tongyiqianwen" and not api_key:
            raise AdminException("Tongyi-Qianwen requires an API key")
        if cls._is_local_factory(factory) and not base_url:
            raise AdminException("Local deployment requires a base_url")

        now_ts = current_timestamp()
        now_dt = datetime_format(datetime.now())
        llm.factory = factory
        llm.model_type = model_type
        llm.model_name = model_name
        llm.api_key = api_key or None
        llm.base_url = base_url or None
        llm.max_tokens = max_tokens
        llm.update_time = now_ts
        llm.update_date = now_dt
        llm.save()
        sync_distributed_model(
            llm_id,
            previous_factory=previous_factory,
            previous_model_type=previous_model_type,
            previous_model_name=previous_model_name,
        )
        return cls.get_llm(llm_id)

    @classmethod
    @DB.connection_context()
    def delete_llm(cls, llm_id: str):
        cls._ensure_table()
        try:
            llm = AdminLLM.get(AdminLLM.id == llm_id)
        except Exception:
            raise AdminException(f"LLM not found: {llm_id}")

        # Remove distributed model from all users
        try:
            remove_distributed_model(llm_id)
        except Exception:
            pass  # Ignore errors if no distributed entries exist

        llm.delete_instance()
        return True

    @classmethod
    @DB.connection_context()
    def toggle_status(cls, llm_id: str):
        cls._ensure_table()
        try:
            llm = AdminLLM.get(AdminLLM.id == llm_id)
        except Exception:
            raise AdminException(f"LLM not found: {llm_id}")
        llm.status = "0" if llm.status == "1" else "1"
        llm.save()
        set_distributed_model_status(llm_id, llm.status == "1")
        return cls.get_llm(llm_id)

    @classmethod
    def _to_dict(cls, llm) -> dict:
        return {
            "id": llm.id,
            "factory": llm.factory,
            "model_type": llm.model_type,
            "model_name": llm.model_name,
            "api_key": llm.api_key,
            "base_url": llm.base_url,
            "max_tokens": llm.max_tokens,
            "status": llm.status,
            "create_date": llm.create_date,
        }

    @staticmethod
    def _normalize_openai_models_url(base_url: str) -> str:
        normalized = (base_url or "").strip().rstrip("/")
        if not normalized:
            raise AdminException("base_url is required")
        for suffix in (
            "/chat/completions",
            "/completions",
            "/embeddings",
            "/rerank",
            "/audio/speech",
            "/audio/transcriptions",
        ):
            if normalized.endswith(suffix):
                normalized = normalized[: -len(suffix)]
                break
        if normalized.endswith("/models"):
            return normalized
        if normalized.endswith("/v1"):
            return f"{normalized}/models"
        return f"{normalized}/v1/models"

    @classmethod
    def _assert_remote_model_exists(cls, factory_key: str, model_name: str, api_key: str, base_url: str):
        factories_requiring_exact_model_check = {
            "VLLM",
            "GPUStack",
            "OpenAI-API-Compatible",
            "Xinference",
            "LocalAI",
            "LM-Studio",
        }
        if factory_key not in factories_requiring_exact_model_check:
            return

        models_url = cls._normalize_openai_models_url(base_url)
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            response = requests.get(models_url, headers=headers, timeout=15)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise AdminException(f"Failed to query model list from {models_url}: {exc}")

        data = payload.get("data", []) if isinstance(payload, dict) else []
        remote_model_names = {
            item.get("id", "").strip()
            for item in data
            if isinstance(item, dict) and item.get("id")
        }
        requested_model_name = (model_name or "").strip()
        if not requested_model_name:
            raise AdminException("model_name is required")
        if requested_model_name not in remote_model_names:
            visible_models = ", ".join(sorted(remote_model_names)) or "(empty)"
            raise AdminException(
                f"Model name '{requested_model_name}' does not exist on the remote service. Available models: {visible_models}"
            )

    @classmethod
    def test_llm(cls, factory: str, model_type: str, model_name: str, api_key: str, base_url: str, max_tokens: int = 4096):
        """
        Test if an LLM model is reachable and working.
        Returns {"ok": True} or raises AdminException on failure.
        """
        from rag.llm import ChatModel, EmbeddingModel, RerankModel

        # Map admin factory name to actual factory key in model dicts
        factory = cls._normalize_factory(factory)
        model_type = cls._normalize_model_type(model_type)
        model_name = cls._normalize_model_name(model_name)
        api_key = cls._normalize_optional_text(api_key)
        base_url = cls._normalize_optional_text(base_url)
        max_tokens = cls._normalize_max_tokens(max_tokens)

        factory_map = {
            "tongyiqianwen": "Tongyi-Qianwen",
            "ollama": "Ollama",
            "vllm": "VLLM",
            "gpushack": "GPUStack",
        }
        factory_key = factory_map.get(factory, factory)
        cls._assert_remote_model_exists(factory_key, model_name, api_key, base_url)

        if model_type == "llm":
            if factory_key not in ChatModel:
                raise AdminException(f"Chat model factory '{factory_key}' is not supported.")
            mdl = ChatModel[factory_key](api_key, model_name, base_url=base_url or None, provider=factory_key)
            try:
                m, tc = mdl.chat(
                    None,
                    [{"role": "user", "content": "Hi"}],
                    {"temperature": 0.5, "max_tokens": min(max_tokens, 10)}
                )
                if "**ERROR**" in (m or ""):
                    raise AdminException(f"Model returned error: {m}")
            except Exception as e:
                raise AdminException(f"Failed to connect to model: {e}")

        elif model_type == "embedding":
            if factory_key not in EmbeddingModel:
                raise AdminException(f"Embedding model factory '{factory_key}' is not supported.")
            if not base_url and factory_key in ["VLLM", "GPUStack", "Ollama"]:
                raise AdminException(f"{factory_key} embedding requires a base_url")
            mdl = EmbeddingModel[factory_key](api_key, model_name, base_url=base_url or None)
            try:
                arr, tc = mdl.encode(["test"])
                if arr is None or (hasattr(arr, 'size') and arr.size == 0) or (hasattr(arr, '__len__') and len(arr) == 0):
                    raise AdminException("Embedding returned empty result")
            except Exception as e:
                raise AdminException(f"Failed to connect to embedding model: {e}")

        elif model_type == "rerank":
            # VLLM and GPUStack use OpenAI-compatible API for rerank.
            if factory_key == "VLLM":
                if factory_key not in RerankModel:
                    raise AdminException(f"Rerank model factory '{factory_key}' is not supported.")
                if not base_url:
                    raise AdminException(f"{factory_key} rerank requires a base_url")
                from rag.llm.rerank_model import VLLMRerank
                mdl = VLLMRerank(api_key or "x", model_name, base_url)
            elif factory_key == "GPUStack":
                if not base_url:
                    raise AdminException(f"{factory_key} rerank requires a base_url")
                from rag.llm.rerank_model import GPUStackRerank
                mdl = GPUStackRerank(api_key, model_name, base_url)
            else:
                if factory_key not in RerankModel:
                    raise AdminException(f"Rerank model factory '{factory_key}' is not supported.")
                mdl = RerankModel[factory_key](api_key, model_name, base_url=base_url or None)
            try:
                arr, tc = mdl.similarity("query", ["document"])
                if arr is None or tc == 0:
                    raise AdminException("Rerank returned empty result")
            except Exception as e:
                raise AdminException(f"Failed to connect to rerank model: {e}")

        else:
            raise AdminException(f"Unknown model_type: {model_type}")

        return {"ok": True}

    @classmethod
    def distribute_to_all_users(cls, llm_id: str):
        """
        Distribute a single admin LLM model to all active non-admin users.
        Delegates to admin_llm_distribute_service.distribute_model_to_all_active_users().
        """
        try:
            result = distribute_model_to_all_active_users(llm_id)
            return result
        except ValueError as e:
            raise AdminException(str(e))
        except Exception as e:
            raise AdminException(f"Distribution failed: {e}")

    @classmethod
    @DB.connection_context()
    def get_distribute_status(cls, llm_id: str):
        """Return how many users already have this model configured."""
        try:
            return get_model_distribute_status(llm_id)
        except Exception:
            raise AdminException(f"LLM not found: {llm_id}")


class KnowledgebaseMgr:
    """Manager for knowledgebase operations in admin panel."""

    @classmethod
    def list_all_kb(cls, keywords="", page=1, page_size=20, orderby="create_time", desc=True):
        """List all knowledge bases across all tenants."""
        try:
            kbs, total = KnowledgebaseService.list_all_for_admin(
                keywords, page, page_size, orderby, desc
            )
            return {"kbs": kbs, "total": total}
        except Exception as e:
            raise AdminException(f"Failed to list knowledge bases: {e}")

    @classmethod
    def update_kb_permission(cls, kb_id: str, permission: str):
        """Update the permission of a knowledge base."""
        from api.db import TenantPermission

        valid_permissions = [
            TenantPermission.ME,
            TenantPermission.TEAM,
            TenantPermission.PUBLIC
        ]
        if permission not in valid_permissions:
            raise AdminException(
                f"Invalid permission value. Must be one of: {valid_permissions}"
            )

        try:
            e, kb = KnowledgebaseService.get_by_id(kb_id)
            if not e:
                raise AdminException("Knowledge base not found.")
            KnowledgebaseService.update_by_id(kb_id, {"permission": permission})
            return True
        except AdminException:
            raise
        except Exception as e:
            raise AdminException(f"Failed to update permission: {e}")


class DocumentMgr:
    """Manager for document operations in admin panel."""

    @classmethod
    @DB.connection_context()
    def list_by_kb_id(cls, kb_id, page=1, page_size=20, orderby="create_time", desc=True, keywords=""):
        """List all documents in a knowledge base for admin."""
        from api.db.db_models import Document, User

        # Get basic fields
        base_fields = [
            Document.id,
            Document.thumbnail,
            Document.kb_id,
            Document.parser_id,
            Document.pipeline_id,
            Document.parser_config,
            Document.source_type,
            Document.type,
            Document.created_by,
            Document.name,
            Document.location,
            Document.size,
            Document.token_num,
            Document.chunk_num,
            Document.progress,
            Document.progress_msg,
            Document.process_begin_at,
            Document.process_duration,
            Document.meta_fields,
            Document.suffix,
            Document.run,
            Document.status,
            Document.create_time,
            Document.create_date,
            Document.update_time,
            Document.update_date,
        ]

        query = Document.select(*base_fields).where(Document.kb_id == kb_id)
        if keywords:
            query = query.where(fn.LOWER(Document.name).contains(keywords.lower()))
        total = query.count()

        if desc:
            query = query.order_by(Document.getter_by(orderby).desc())
        else:
            query = query.order_by(Document.getter_by(orderby).asc())

        if page and page_size:
            query = query.paginate(page, page_size)

        docs = []
        for doc in query:
            doc_dict = {
                'id': doc.id,
                'thumbnail': doc.thumbnail,
                'kb_id': doc.kb_id,
                'parser_id': doc.parser_id,
                'pipeline_id': doc.pipeline_id,
                'parser_config': doc.parser_config,
                'source_type': doc.source_type,
                'type': doc.type,
                'created_by': doc.created_by,
                'name': doc.name,
                'location': doc.location,
                'size': doc.size,
                'token_num': doc.token_num,
                'chunk_num': doc.chunk_num,
                'progress': doc.progress,
                'progress_msg': doc.progress_msg,
                'process_begin_at': doc.process_begin_at.isoformat() if doc.process_begin_at else None,
                'process_duration': doc.process_duration,
                'meta_fields': doc.meta_fields,
                'encrypted_upload': FileService.is_encrypted_upload(doc),
                'suffix': doc.suffix,
                'run': doc.run,
                'status': doc.status,
                'create_time': doc.create_time,
                'create_date': doc.create_date.isoformat() if doc.create_date else None,
                'update_time': doc.update_time,
                'update_date': doc.update_date.isoformat() if doc.update_date else None,
            }
            # Get creator nickname if available
            if doc.created_by:
                try:
                    users = User.select(User.nickname).where(User.id == doc.created_by).limit(1)
                    for u in users:
                        doc_dict['nickname'] = u.nickname
                        break
                except Exception:
                    doc_dict['nickname'] = None
            docs.append(doc_dict)

        return {"docs": docs, "total": total}

    @classmethod
    @DB.connection_context()
    def download_all_by_kb_id(cls, kb_id):
        """Get all documents in a knowledge base for admin download."""
        from api.db.db_models import Document

        docs = []
        for doc in Document.select().where(Document.kb_id == kb_id):
            docs.append({
                'id': doc.id,
                'name': doc.name,
                'size': doc.size,
            })

        return docs
