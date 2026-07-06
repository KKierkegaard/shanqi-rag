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
from api.db.db_models import DB, UserLoginHistory
from api.db.services.common_service import CommonService
from common.misc_utils import get_uuid
from common.time_utils import get_format_time


class UserLoginHistoryService(CommonService):
    """Service class for managing user login history."""
    model = UserLoginHistory

    @classmethod
    @DB.connection_context()
    def create_login_record(cls, user_id, login_channel=None, ip_address=None, user_agent=None):
        """Create a new login history record."""
        try:
            login_record = {
                "id": get_uuid(),
                "user_id": user_id,
                "login_time": get_format_time(),
                "login_channel": login_channel,
                "ip_address": ip_address,
                "user_agent": user_agent,
            }
            return cls.insert(**login_record)
        except Exception as e:
            logging.exception(f"Failed to create login history record: {e}")
            return None

    @classmethod
    @DB.connection_context()
    def get_user_login_history(cls, user_id, limit=100, offset=0):
        """Get login history for a user."""
        try:
            query = cls.model.select().where(
                cls.model.user_id == user_id
            ).order_by(
                cls.model.login_time.desc()
            ).limit(limit).offset(offset)
            return list(query)
        except Exception as e:
            logging.exception(f"Failed to get login history: {e}")
            return []

    @classmethod
    @DB.connection_context()
    def count_user_login_history(cls, user_id):
        """Count total login records for a user."""
        try:
            return cls.model.select().where(
                cls.model.user_id == user_id
            ).count()
        except Exception as e:
            logging.exception(f"Failed to count login history: {e}")
            return 0

