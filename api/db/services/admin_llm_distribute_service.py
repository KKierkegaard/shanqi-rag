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
"""
Shared service for distributing admin-configured LLM models to individual users.

AdminLLM table: stores the models configured by the administrator.
TenantLLM table: per-user LLM credentials, one row per (tenant_id, factory, model_name).

This service reads AdminLLM entries and populates the TenantLLM table so that
every user can immediately use admin-distributed models without manual setup.
"""

from api.db.db_models import DB, AdminLLM, Tenant, TenantLLM, User
from common.constants import ActiveEnum, StatusEnum


# Map admin factory name → system factory key used in tenant_llm / ChatModel dicts
FACTORY_KEY_MAP = {
    "tongyiqianwen": "Tongyi-Qianwen",
    "ollama": "Ollama",
    "vllm": "VLLM",
    "gpushack": "GPUStack",
}

# Map admin model_type → system model_type (as stored in tenant_llm.model_type)
MODEL_TYPE_MAP = {
    "llm": "chat",
    "chat": "chat",
    "embedding": "embedding",
    "rerank": "rerank",
    "reranker": "rerank",
    # 兼容旧的映射
    "text embedding": "embedding",
    "text re-rank": "rerank",
}

TENANT_DEFAULT_FIELD_MAP = {
    "chat": Tenant.llm_id,
    "embedding": Tenant.embd_id,
    "rerank": Tenant.rerank_id,
}


def _system_factory(admin_factory: str) -> str:
    raw_factory = str(admin_factory or "")
    return FACTORY_KEY_MAP.get(raw_factory.lower(), raw_factory)


def _system_model_type(admin_model_type: str) -> str:
    raw_model_type = str(admin_model_type or "").strip()
    return MODEL_TYPE_MAP.get(raw_model_type.lower(), raw_model_type.lower())


def _model_type_aliases(model_type: str) -> list[str]:
    system_model_type = _system_model_type(model_type)
    aliases = {
        "chat": ["chat", "llm"],
        "embedding": ["embedding", "text embedding", "text-embedding", "text_embedding"],
        "rerank": ["rerank", "reranker", "text re-rank", "text rerank", "text-re-rank", "text_rerank"],
    }
    return aliases.get(system_model_type, [system_model_type])


def _model_id(llm_name: str, llm_factory: str) -> str:
    return f"{llm_name}@{llm_factory}" if llm_factory else llm_name


def _tenant_has_model(tenant_id: str, model_id: str, model_type: str) -> bool:
    if not model_id:
        return False

    from api.db.services.tenant_llm_service import TenantLLMService

    llm_name, llm_factory = TenantLLMService.split_model_name_and_factory(model_id)
    query = TenantLLM.select().where(
        (TenantLLM.tenant_id == tenant_id)
        & (TenantLLM.llm_name == llm_name)
        & (TenantLLM.model_type.in_(_model_type_aliases(model_type)))
        & (TenantLLM.status == StatusEnum.VALID.value)
    )
    if llm_factory:
        query = query.where(TenantLLM.llm_factory == llm_factory)
    for llm in query:
        if TenantLLMService.has_connection_info(llm):
            return True
    return False


def _ensure_tenant_default_model(user_id: str, model_type: str, llm_name: str, llm_factory: str):
    """Set a tenant default only when the current default is empty or unauthorized."""
    field = TENANT_DEFAULT_FIELD_MAP.get(model_type)
    if not field:
        return

    tenant = Tenant.get_or_none(Tenant.id == user_id)
    if not tenant:
        return

    current_model_id = getattr(tenant, field.name, "") or ""
    if _tenant_has_model(user_id, current_model_id, model_type):
        return

    Tenant.update({field: _model_id(llm_name, llm_factory)}).where(Tenant.id == user_id).execute()


def _replace_tenant_default_model(user_id: str, model_type: str, old_model_id: str, new_model_id: str = ""):
    field = TENANT_DEFAULT_FIELD_MAP.get(model_type)
    if not field:
        return

    tenant = Tenant.get_or_none(Tenant.id == user_id)
    if not tenant:
        return

    current_model_id = getattr(tenant, field.name, "") or ""
    if current_model_id != old_model_id:
        return

    replacement_model_id = new_model_id or ""
    if replacement_model_id and _tenant_has_model(user_id, replacement_model_id, model_type):
        Tenant.update({field: replacement_model_id}).where(Tenant.id == user_id).execute()
        return

    from api.db.services.tenant_llm_service import TenantLLMService

    fallback_model_id = TenantLLMService.get_first_available_model_id(user_id, model_type) or ""
    Tenant.update({field: fallback_model_id}).where(Tenant.id == user_id).execute()


def _upsert_model_for_user(user_id: str, admin_llm) -> str:
    system_factory = _system_factory(admin_llm.factory)
    system_model_type = _system_model_type(admin_llm.model_type)

    # TenantLLM's primary key is (tenant_id, llm_factory, llm_name), so the
    # upsert key must match that shape. model_type is refreshed on update.
    rows = TenantLLM.select().where(
        (TenantLLM.tenant_id == user_id)
        & (TenantLLM.llm_factory == system_factory)
        & (TenantLLM.llm_name == admin_llm.model_name)
    )

    values = {
        "model_type": system_model_type,
        "api_key": admin_llm.api_key,
        "api_base": admin_llm.base_url,
        "max_tokens": admin_llm.max_tokens,
        "status": StatusEnum.VALID.value,
    }

    if rows.exists():
        TenantLLM.update(**values).where(
            (TenantLLM.tenant_id == user_id)
            & (TenantLLM.llm_factory == system_factory)
            & (TenantLLM.llm_name == admin_llm.model_name)
        ).execute()
        action = "updated"
    else:
        TenantLLM.insert(
            tenant_id=user_id,
            llm_factory=system_factory,
            llm_name=admin_llm.model_name,
            **values,
        ).execute()
        action = "created"

    _ensure_tenant_default_model(
        user_id,
        system_model_type,
        admin_llm.model_name,
        system_factory,
    )
    return action


def _active_non_admin_users():
    return User.select().where(
        (User.is_superuser == False)
        & (User.is_active == ActiveEnum.ACTIVE.value)
        & (User.status == StatusEnum.VALID.value)
    )


def get_all_active_admin_llms():
    """Return all active AdminLLM records."""
    with DB.connection_context():
        return list(AdminLLM.select().where(AdminLLM.status == "1"))


def distribute_all_models_to_user(user_id: str):
    """
    Apply every active admin LLM model to a single user.
    Existing entries are updated (api_key/address refreshed), missing entries created.
    """
    with DB.connection_context():
        for admin_llm in get_all_active_admin_llms():
            _upsert_model_for_user(user_id, admin_llm)


def distribute_model_to_all_active_users(admin_llm_id: str):
    """
    Distribute a single admin LLM model to all active non-admin users.
    Returns {"created": N, "updated": M, "total_users": K}.
    """
    with DB.connection_context():
        admin_llm = AdminLLM.get(AdminLLM.id == admin_llm_id)
        if admin_llm.status != StatusEnum.VALID.value:
            raise ValueError("Cannot distribute an inactive model")

        users = list(_active_non_admin_users())
        total = len(users)
        created = 0
        updated = 0

        for user in users:
            action = _upsert_model_for_user(user.id, admin_llm)
            if action == "updated":
                updated += 1
            else:
                created += 1

        return {"created": created, "updated": updated, "total_users": total}


def sync_distributed_model(admin_llm_id: str, previous_factory: str | None = None,
                           previous_model_type: str | None = None, previous_model_name: str | None = None) -> dict:
    """
    Synchronize an updated admin model to already-distributed tenant rows.
    Handles credential/base_url/max_tokens changes and model renames.
    Returns {"updated": N, "renamed": M}.
    """
    with DB.connection_context():
        admin_llm = AdminLLM.get(AdminLLM.id == admin_llm_id)

        old_factory = _system_factory(previous_factory if previous_factory is not None else admin_llm.factory)
        old_model_type = _system_model_type(
            previous_model_type if previous_model_type is not None else admin_llm.model_type
        )
        old_model_name = previous_model_name if previous_model_name is not None else admin_llm.model_name
        old_model_id = _model_id(old_model_name, old_factory)

        new_factory = _system_factory(admin_llm.factory)
        new_model_type = _system_model_type(admin_llm.model_type)
        new_model_id = _model_id(admin_llm.model_name, new_factory)

        values = {
            "model_type": new_model_type,
            "api_key": admin_llm.api_key,
            "api_base": admin_llm.base_url,
            "max_tokens": admin_llm.max_tokens,
            "status": admin_llm.status,
        }

        rows = list(
            TenantLLM.select().where(
                (TenantLLM.llm_factory == old_factory)
                & (TenantLLM.llm_name == old_model_name)
                & (TenantLLM.model_type.in_(_model_type_aliases(old_model_type)))
            )
        )

        updated = 0
        renamed = 0
        for row in rows:
            if row.llm_factory == new_factory and row.llm_name == admin_llm.model_name:
                TenantLLM.update(**values).where(
                    (TenantLLM.tenant_id == row.tenant_id)
                    & (TenantLLM.llm_factory == row.llm_factory)
                    & (TenantLLM.llm_name == row.llm_name)
                ).execute()
                updated += 1
            else:
                target_row = TenantLLM.get_or_none(
                    (TenantLLM.tenant_id == row.tenant_id)
                    & (TenantLLM.llm_factory == new_factory)
                    & (TenantLLM.llm_name == admin_llm.model_name)
                )
                if target_row:
                    merged_values = dict(values)
                    merged_values["used_tokens"] = max(target_row.used_tokens or 0, row.used_tokens or 0)
                    TenantLLM.update(**merged_values).where(
                        (TenantLLM.tenant_id == target_row.tenant_id)
                        & (TenantLLM.llm_factory == target_row.llm_factory)
                        & (TenantLLM.llm_name == target_row.llm_name)
                    ).execute()
                    row.delete_instance()
                else:
                    TenantLLM.update(
                        llm_factory=new_factory,
                        llm_name=admin_llm.model_name,
                        **values,
                    ).where(
                        (TenantLLM.tenant_id == row.tenant_id)
                        & (TenantLLM.llm_factory == row.llm_factory)
                        & (TenantLLM.llm_name == row.llm_name)
                    ).execute()
                renamed += 1

            _replace_tenant_default_model(row.tenant_id, old_model_type, old_model_id, new_model_id)

        return {"updated": updated, "renamed": renamed}


def set_distributed_model_status(admin_llm_id: str, enabled: bool) -> dict:
    """
    Enable/disable a distributed admin model for all users.
    Disable keeps rows but marks them invalid so they are not usable.
    Enable re-distributes the model to all active users and repairs defaults.
    """
    with DB.connection_context():
        admin_llm = AdminLLM.get(AdminLLM.id == admin_llm_id)
        system_factory = _system_factory(admin_llm.factory)
        system_model_type = _system_model_type(admin_llm.model_type)
        model_id = _model_id(admin_llm.model_name, system_factory)

        if enabled:
            return distribute_model_to_all_active_users(admin_llm_id)

        affected = TenantLLM.update(status=StatusEnum.INVALID.value).where(
            (TenantLLM.llm_factory == system_factory)
            & (TenantLLM.llm_name == admin_llm.model_name)
            & (TenantLLM.model_type.in_(_model_type_aliases(system_model_type)))
        ).execute()

        tenants = list(
            Tenant.select(Tenant.id).where(
                TENANT_DEFAULT_FIELD_MAP[system_model_type] == model_id
            )
        )
        for tenant in tenants:
            _replace_tenant_default_model(tenant.id, system_model_type, model_id, "")

        return {"disabled": affected}


def get_model_distribute_status(admin_llm_id: str) -> dict:
    """
    Return how many active non-admin users have this model configured.
    """
    with DB.connection_context():
        admin_llm = AdminLLM.get(AdminLLM.id == admin_llm_id)
        system_factory = _system_factory(admin_llm.factory)
        system_model_type = _system_model_type(admin_llm.model_type)

        total_users = _active_non_admin_users().count()
        distributed = (
            TenantLLM.select(TenantLLM.tenant_id)
            .join(User, on=(TenantLLM.tenant_id == User.id))
            .where(
                (User.is_superuser == False)
                & (User.is_active == ActiveEnum.ACTIVE.value)
                & (User.status == StatusEnum.VALID.value)
                & (TenantLLM.llm_factory == system_factory)
                & (TenantLLM.llm_name == admin_llm.model_name)
                & (TenantLLM.model_type.in_(_model_type_aliases(system_model_type)))
                & (TenantLLM.status == StatusEnum.VALID.value)
                & (
                    ((~TenantLLM.api_key.is_null()) & (TenantLLM.api_key != ""))
                    | ((~TenantLLM.api_base.is_null()) & (TenantLLM.api_base != ""))
                )
            )
            .distinct()
            .count()
        )

        return {"total_users": total_users, "distributed": distributed}


def remove_distributed_model(admin_llm_id: str) -> dict:
    """
    Remove a model from all users' TenantLLM entries when admin model is deleted.
    Returns {"deleted": N} where N is the number of entries deleted.
    """
    with DB.connection_context():
        admin_llm = AdminLLM.get(AdminLLM.id == admin_llm_id)
        system_factory = _system_factory(admin_llm.factory)
        system_model_type = _system_model_type(admin_llm.model_type)
        model_id = _model_id(admin_llm.model_name, system_factory)

        tenants = list(
            Tenant.select(Tenant.id).where(
                TENANT_DEFAULT_FIELD_MAP[system_model_type] == model_id
            )
        )

        deleted = TenantLLM.delete().where(
            (TenantLLM.llm_factory == system_factory) &
            (TenantLLM.llm_name == admin_llm.model_name) &
            (TenantLLM.model_type.in_(_model_type_aliases(system_model_type)))
        ).execute()

        for tenant in tenants:
            _replace_tenant_default_model(tenant.id, system_model_type, model_id, "")

        return {"deleted": deleted}
