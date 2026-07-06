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
from peewee import fn

from api.db.db_models import DB, ConversationFeedback
from api.db.services.common_service import CommonService
from common.misc_utils import get_uuid
from common.time_utils import current_timestamp, get_format_time


class ConversationFeedbackService(CommonService):
    model = ConversationFeedback

    @staticmethod
    def _find_previous_question(messages, assistant_index: int) -> str:
        for index in range(assistant_index - 1, -1, -1):
            message = messages[index] or {}
            if message.get("role") == "user":
                return message.get("content", "") or ""
        return ""

    @classmethod
    @DB.connection_context()
    def upsert_from_conversation(cls, conv: dict, assistant_index: int, thumbup: bool, feedback: str, user) -> None:
        if not cls.model.table_exists():
            cls.model.create_table(safe=True)

        messages = conv.get("message") or []
        if assistant_index < 0 or assistant_index >= len(messages):
            return

        assistant_message = messages[assistant_index] or {}
        if assistant_message.get("role") != "assistant":
            return

        message_id = assistant_message.get("id", "")
        if not message_id:
            return

        now = current_timestamp()
        values = {
            "user_id": getattr(user, "id", None) or conv.get("user_id"),
            "user_email": getattr(user, "email", "") or "",
            "user_nickname": getattr(user, "nickname", "") or "",
            "dialog_id": conv.get("dialog_id", ""),
            "dialog_name": conv.get("dialog_name", ""),
            "conversation_id": conv.get("id", ""),
            "conversation_name": conv.get("name", ""),
            "message_id": message_id,
            "question": cls._find_previous_question(messages, assistant_index),
            "answer": assistant_message.get("content", "") or "",
            "thumbup": bool(thumbup),
            "feedback": feedback or "",
            "update_time": now,
            "update_date": get_format_time(),
        }

        existing = cls.model.get_or_none(
            (cls.model.conversation_id == values["conversation_id"])
            & (cls.model.message_id == message_id)
        )
        if existing:
            cls.model.update(values).where(cls.model.id == existing.id).execute()
            return

        values.update({
            "id": get_uuid(),
            "create_time": now,
            "create_date": get_format_time(),
        })
        cls.model.insert(values).execute()

    @classmethod
    @DB.connection_context()
    def list_feedback(cls, page=1, page_size=20, feedback_type="", keywords=""):
        page = max(int(page or 1), 1)
        page_size = min(max(int(page_size or 20), 1), 200)
        query = cls.model.select()

        if feedback_type == "up":
            query = query.where(cls.model.thumbup == True)
        elif feedback_type == "down":
            query = query.where(cls.model.thumbup == False)

        keywords = (keywords or "").strip()
        if keywords:
            pattern = f"%{keywords}%"
            query = query.where(
                (cls.model.user_email ** pattern)
                | (cls.model.user_nickname ** pattern)
                | (cls.model.dialog_name ** pattern)
                | (cls.model.conversation_name ** pattern)
                | (cls.model.question ** pattern)
                | (cls.model.answer ** pattern)
                | (cls.model.feedback ** pattern)
            )

        total = query.count()
        rows = (
            query
            .order_by(cls.model.update_time.desc(), cls.model.create_time.desc())
            .paginate(page, page_size)
        )
        return [row.to_dict() for row in rows], total
