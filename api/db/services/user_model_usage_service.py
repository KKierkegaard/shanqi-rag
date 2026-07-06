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
from api.db.db_models import DB, UserModelUsage
from api.db.services.common_service import CommonService
from common.misc_utils import get_uuid
from common.time_utils import get_format_time


class UserModelUsageService(CommonService):
    """Service class for managing user model usage records."""
    model = UserModelUsage

    @classmethod
    @DB.connection_context()
    def create_usage_record(cls, user_id, tenant_id, model_name, model_type, used_tokens, dialog_id=None, kb_id=None):
        """Create a new model usage record."""
        try:
            cls.model.create_table(safe=True)
            usage_record = {
                "id": get_uuid(),
                "user_id": user_id,
                "tenant_id": tenant_id,
                "model_name": model_name,
                "model_type": model_type,
                "used_tokens": used_tokens,
                "call_time": get_format_time(),
                "dialog_id": dialog_id,
                "kb_id": kb_id,
            }
            return cls.insert(**usage_record)
        except Exception as e:
            logging.exception(f"Failed to create model usage record: {e}")
            return None

    @classmethod
    @DB.connection_context()
    def get_user_model_usage(cls, user_id, limit=100, offset=0):
        """Get model usage records for a user."""
        try:
            query = cls.model.select().where(
                cls.model.user_id == user_id
            ).order_by(
                cls.model.call_time.desc()
            ).limit(limit).offset(offset)
            return list(query)
        except Exception as e:
            logging.exception(f"Failed to get model usage: {e}")
            return []

    @classmethod
    @DB.connection_context()
    def count_user_model_usage(cls, user_id):
        """Count total model usage records for a user."""
        try:
            return cls.model.select().where(
                cls.model.user_id == user_id
            ).count()
        except Exception as e:
            logging.exception(f"Failed to count model usage: {e}")
            return 0

    @classmethod
    @DB.connection_context()
    def get_user_model_usage_summary(cls, user_id):
        """Get model usage summary grouped by model name and type."""
        try:
            from peewee import fn
            query = (
                cls.model.select(
                    cls.model.model_name,
                    cls.model.model_type,
                    fn.COUNT(cls.model.id).alias('call_count'),
                    fn.SUM(cls.model.used_tokens).alias('total_tokens')
                )
                .where(cls.model.user_id == user_id)
                .group_by(cls.model.model_name, cls.model.model_type)
                .order_by(fn.COUNT(cls.model.id).desc())
            )
            results = []
            for item in query:
                # Peewee聚合字段需要通过getattr访问
                call_count = getattr(item, 'call_count', 0) if hasattr(item, 'call_count') else 0
                total_tokens = getattr(item, 'total_tokens', 0) if hasattr(item, 'total_tokens') else 0
                results.append({
                    'model_name': item.model_name,
                    'model_type': item.model_type,
                    'call_count': int(call_count) if call_count else 0,
                    'total_tokens': int(total_tokens) if total_tokens else 0
                })
            return results
        except Exception as e:
            logging.exception(f"Failed to get model usage summary: {e}")
            return []
