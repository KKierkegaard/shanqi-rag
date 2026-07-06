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

from api.db.db_models import ConversationActivity, DB
from api.db.services.common_service import CommonService
from common.misc_utils import get_uuid
from common.time_utils import get_format_time


class ConversationActivityService(CommonService):
    model = ConversationActivity

    @classmethod
    @DB.connection_context()
    def create_activity(
        cls,
        user_id: str,
        tenant_id: str | None = None,
        dialog_id: str | None = None,
        conversation_id: str | None = None,
        message_id: str | None = None,
        question: str | None = None,
    ):
        try:
            cls.model.create_table(safe=True)
            return cls.insert(
                id=get_uuid(),
                user_id=user_id,
                tenant_id=tenant_id,
                dialog_id=dialog_id,
                conversation_id=conversation_id,
                message_id=message_id,
                question=question,
                activity_time=get_format_time(),
            )
        except Exception as exc:
            logging.exception("Failed to create conversation activity: %s", exc)
            return None
