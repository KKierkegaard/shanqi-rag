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
import os
import logging
from langfuse import Langfuse
from common import settings
from common.constants import LLMType, StatusEnum
from api.db.db_models import DB, LLMFactories, TenantLLM
from api.db.services.common_service import CommonService
from api.db.services.langfuse_service import TenantLangfuseService
from api.db.services.user_service import TenantService
from rag.llm import ChatModel, CvModel, EmbeddingModel, RerankModel, Seq2txtModel


class LLMFactoriesService(CommonService):
    model = LLMFactories


class TenantLLMService(CommonService):
    model = TenantLLM
    NO_API_KEY_REQUIRED_FACTORIES = {
        "Builtin",
        "FastEmbed",
        "LM-Studio",
        "LocalAI",
        "Xinference",
        "HuggingFace",
        "ModelScope",
        "VLLM",
        "OpenAI-API-Compatible",
        "GPUStack",
        "Ollama",
    }

    @staticmethod
    def normalize_model_type(model_type) -> str:
        model_type = (model_type.value if hasattr(model_type, "value") else str(model_type or "")).lower()
        compact = model_type.replace(" ", "").replace("-", "").replace("_", "")
        if compact in {"llm", "chat"}:
            return LLMType.CHAT.value
        if compact in {"textembedding", "embedding"}:
            return LLMType.EMBEDDING.value
        if compact in {"textrerank", "rerank", "reranker"}:
            return LLMType.RERANK.value
        if compact in {"image2text", "vision"}:
            return LLMType.IMAGE2TEXT.value
        if compact in {"speech2text", "asr"}:
            return LLMType.SPEECH2TEXT.value
        return model_type

    @staticmethod
    def _model_id(llm_name: str, llm_factory: str | None = None) -> str:
        return f"{llm_name}@{llm_factory}" if llm_factory else llm_name

    @staticmethod
    def has_connection_info(llm) -> bool:
        api_key = str(getattr(llm, "api_key", "") or "").strip()
        api_base = str(getattr(llm, "api_base", "") or "").strip()
        llm_factory = getattr(llm, "llm_factory", "")
        return bool(
            api_key
            or (api_base and llm_factory in TenantLLMService.NO_API_KEY_REQUIRED_FACTORIES)
            or llm_factory in {"Builtin", "FastEmbed"}
        )

    @classmethod
    @DB.connection_context()
    def get_first_available_model_id(cls, tenant_id: str, model_type) -> str:
        model_type = cls.normalize_model_type(model_type)
        objs = cls.model.select().where(
            (cls.model.tenant_id == tenant_id)
            & (cls.model.status == StatusEnum.VALID.value)
        )
        for obj in objs:
            if cls.normalize_model_type(obj.model_type) == model_type and cls.has_connection_info(obj):
                return cls._model_id(obj.llm_name, obj.llm_factory)
        return ""

    @classmethod
    @DB.connection_context()
    def get_api_key(cls, tenant_id, model_name):
        mdlnm, fid = TenantLLMService.split_model_name_and_factory(model_name)
        if not fid:
            objs = cls.query(tenant_id=tenant_id, llm_name=mdlnm, status=StatusEnum.VALID.value)
        else:
            objs = cls.query(tenant_id=tenant_id, llm_name=mdlnm, llm_factory=fid, status=StatusEnum.VALID.value)

        if (not objs) and fid:
            if fid == "LocalAI":
                mdlnm += "___LocalAI"
            elif fid == "HuggingFace":
                mdlnm += "___HuggingFace"
            elif fid == "OpenAI-API-Compatible":
                mdlnm += "___OpenAI-API"
            elif fid == "VLLM":
                mdlnm += "___VLLM"
            objs = cls.query(tenant_id=tenant_id, llm_name=mdlnm, llm_factory=fid, status=StatusEnum.VALID.value)
        if not objs:
            return None
        for obj in objs:
            if cls.has_connection_info(obj):
                return obj
        return None

    @classmethod
    @DB.connection_context()
    def get_my_llms(cls, tenant_id):
        fields = [cls.model.llm_factory, LLMFactories.logo, LLMFactories.tags, cls.model.model_type, cls.model.llm_name,
                  cls.model.used_tokens, cls.model.status]
        objs = cls.model.select(*fields).join(LLMFactories, on=(cls.model.llm_factory == LLMFactories.name)).where(
            cls.model.tenant_id == tenant_id,
            (cls.model.status == StatusEnum.VALID.value),
            (
                ((~cls.model.api_key.is_null()) & (cls.model.api_key != ""))
                | ((~cls.model.api_base.is_null()) & (cls.model.api_base != ""))
            ),
        ).dicts()

        return list(objs)

    @staticmethod
    def split_model_name_and_factory(model_name):
        if not model_name:
            return model_name, None
        arr = model_name.split("@")
        if len(arr) < 2:
            return model_name, None
        if len(arr) > 2:
            return "@".join(arr[0:-1]), arr[-1]

        # model name must be xxx@yyy
        try:
            model_factories = settings.FACTORY_LLM_INFOS
            if not model_factories:
                return arr[0], arr[1]
            model_providers = set([f["name"] for f in model_factories])
            if arr[-1] not in model_providers:
                # Be tolerant here: some distributed/tenant-bound model ids already
                # come in the canonical llm_name@factory form even if the provider
                # list in settings is stale or uses a slightly different label.
                return arr[0], arr[1]
            return arr[0], arr[-1]
        except Exception as e:
            logging.exception(f"TenantLLMService.split_model_name_and_factory got exception: {e}")
        return arr[0], arr[1]

    @classmethod
    @DB.connection_context()
    def get_model_config(cls, tenant_id, llm_type, llm_name=None):
        from api.db.services.llm_service import LLMService
        e, tenant = TenantService.get_by_id(tenant_id)
        if not e:
            raise LookupError("租户不存在")

        llm_type_value = cls.normalize_model_type(llm_type)

        if llm_type_value == LLMType.EMBEDDING.value:
            mdlnm = tenant.embd_id if not llm_name else llm_name
        elif llm_type_value == LLMType.SPEECH2TEXT.value:
            mdlnm = tenant.asr_id
        elif llm_type_value == LLMType.IMAGE2TEXT.value:
            mdlnm = tenant.img2txt_id if not llm_name else llm_name
        elif llm_type_value == LLMType.CHAT.value:
            mdlnm = tenant.llm_id if not llm_name else llm_name
            if not mdlnm:
                mdlnm = cls.get_first_available_model_id(tenant_id, LLMType.CHAT.value)
        elif llm_type_value == LLMType.RERANK.value:
            mdlnm = tenant.rerank_id if not llm_name else llm_name
        else:
            assert False, "LLM type error"

        if not mdlnm:
            llm_type_name = {
                LLMType.EMBEDDING.value: "embedding",
                LLMType.SPEECH2TEXT.value: "ASR",
                LLMType.IMAGE2TEXT.value: "image2text",
                LLMType.CHAT.value: "chat",
                LLMType.RERANK.value: "rerank",
            }.get(llm_type_value, llm_type_value)
            raise LookupError(f"租户未配置{llm_type_name}模型")

        model_config = cls.get_api_key(tenant_id, mdlnm)
        mdlnm, fid = TenantLLMService.split_model_name_and_factory(mdlnm)
        if not model_config:  # for some cases seems fid mismatch
            model_config = cls.get_api_key(tenant_id, mdlnm)
        if not model_config and not llm_name:
            fallback_model_id = cls.get_first_available_model_id(tenant_id, llm_type_value)
            if fallback_model_id:
                model_config = cls.get_api_key(tenant_id, fallback_model_id)
                mdlnm, fid = TenantLLMService.split_model_name_and_factory(fallback_model_id)
        if model_config:
            model_config = model_config.to_dict()
        elif llm_type_value == LLMType.EMBEDDING.value and fid == 'Builtin' and "tei-" in os.getenv("COMPOSE_PROFILES", "") and mdlnm == os.getenv('TEI_MODEL', ''):
            embedding_cfg = settings.EMBEDDING_CFG
            model_config = {"llm_factory": 'Builtin', "api_key": embedding_cfg["api_key"], "llm_name": mdlnm, "api_base": embedding_cfg["base_url"]}
        else:
            raise LookupError(f"模型({mdlnm}@{fid})未授权")

        llm = LLMService.query(llm_name=mdlnm) if not fid else LLMService.query(llm_name=mdlnm, fid=fid)
        if not llm and fid:  # for some cases seems fid mismatch
            llm = LLMService.query(llm_name=mdlnm)
        if llm:
            model_config["is_tools"] = llm[0].is_tools
        return model_config

    @classmethod
    @DB.connection_context()
    def model_instance(cls, tenant_id, llm_type, llm_name=None, lang="Chinese", **kwargs):
        model_config = TenantLLMService.get_model_config(tenant_id, llm_type, llm_name)
        kwargs.update({"provider": model_config["llm_factory"]})
        llm_type_value = cls.normalize_model_type(llm_type)
        if llm_type_value == LLMType.EMBEDDING.value:
            if model_config["llm_factory"] not in EmbeddingModel:
                return None
            return EmbeddingModel[model_config["llm_factory"]](model_config["api_key"], model_config["llm_name"],
                                                               base_url=model_config["api_base"])

        if llm_type_value == LLMType.RERANK.value:
            if model_config["llm_factory"] not in RerankModel:
                return None
            return RerankModel[model_config["llm_factory"]](model_config["api_key"], model_config["llm_name"],
                                                            base_url=model_config["api_base"])

        if llm_type_value == LLMType.IMAGE2TEXT.value:
            if model_config["llm_factory"] not in CvModel:
                return None
            return CvModel[model_config["llm_factory"]](model_config["api_key"], model_config["llm_name"], lang,
                                                        base_url=model_config["api_base"], **kwargs)

        if llm_type_value == LLMType.CHAT.value:
            if model_config["llm_factory"] not in ChatModel:
                return None
            return ChatModel[model_config["llm_factory"]](model_config["api_key"], model_config["llm_name"],
                                                          base_url=model_config["api_base"], **kwargs)

        if llm_type_value == LLMType.SPEECH2TEXT.value:
            if model_config["llm_factory"] not in Seq2txtModel:
                return None
            return Seq2txtModel[model_config["llm_factory"]](key=model_config["api_key"],
                                                             model_name=model_config["llm_name"], lang=lang,
                                                             base_url=model_config["api_base"])
        return None

    @classmethod
    @DB.connection_context()
    def increase_usage(cls, tenant_id, llm_type, used_tokens, llm_name=None):
        e, tenant = TenantService.get_by_id(tenant_id)
        if not e:
            logging.error(f"Tenant not found: {tenant_id}")
            return 0
        llm_type_value = cls.normalize_model_type(llm_type)

        llm_map = {
            LLMType.EMBEDDING.value: tenant.embd_id if not llm_name else llm_name,
            LLMType.SPEECH2TEXT.value: tenant.asr_id,
            LLMType.IMAGE2TEXT.value: tenant.img2txt_id,
            LLMType.CHAT.value: tenant.llm_id if not llm_name else llm_name,
            LLMType.RERANK.value: tenant.rerank_id if not llm_name else llm_name,
        }

        mdlnm = llm_map.get(llm_type_value)
        if mdlnm is None:
            logging.error(f"LLM type error: {llm_type}")
            return 0

        llm_name, llm_factory = TenantLLMService.split_model_name_and_factory(mdlnm)

        try:
            num = (
                cls.model.update(used_tokens=cls.model.used_tokens + used_tokens)
                .where(cls.model.tenant_id == tenant_id, cls.model.llm_name == llm_name,
                       cls.model.llm_factory == llm_factory if llm_factory else True)
                .execute()
            )
        except Exception:
            logging.exception(
                "TenantLLMService.increase_usage got exception,Failed to update used_tokens for tenant_id=%s, llm_name=%s",
                tenant_id, llm_name)
            return 0

        return num

    @classmethod
    @DB.connection_context()
    def get_openai_models(cls):
        objs = cls.model.select().where((cls.model.llm_factory == "OpenAI"),
                                        ~(cls.model.llm_name == "text-embedding-3-small"),
                                        ~(cls.model.llm_name == "text-embedding-3-large")).dicts()
        return list(objs)

    @classmethod
    @DB.connection_context()
    def delete_by_tenant_id(cls, tenant_id):
        return cls.model.delete().where(cls.model.tenant_id == tenant_id).execute()

    @staticmethod
    def llm_id2llm_type(llm_id: str) -> str | None:
        from api.db.services.llm_service import LLMService
        llm_id, *_ = TenantLLMService.split_model_name_and_factory(llm_id)
        llm_factories = settings.FACTORY_LLM_INFOS
        if llm_factories:
            for llm_factory in llm_factories:
                for llm in llm_factory["llm"]:
                    if llm_id == llm["llm_name"]:
                        return TenantLLMService.normalize_model_type(llm["model_type"].split(",")[-1])

        for llm in LLMService.query(llm_name=llm_id):
            return TenantLLMService.normalize_model_type(llm.model_type)

        llm = TenantLLMService.get_or_none(llm_name=llm_id)
        if llm:
            return TenantLLMService.normalize_model_type(llm.model_type)
        for llm in TenantLLMService.query(llm_name=llm_id):
            return TenantLLMService.normalize_model_type(llm.model_type)
        return None


class LLM4Tenant:
    def __init__(self, tenant_id, llm_type, llm_name=None, lang="Chinese", **kwargs):
        self.tenant_id = tenant_id
        self.llm_type = llm_type
        self.llm_name = llm_name
        self.mdl = TenantLLMService.model_instance(tenant_id, llm_type, llm_name, lang=lang, **kwargs)
        assert self.mdl, "Can't find model for {}/{}/{}".format(tenant_id, llm_type, llm_name)
        model_config = TenantLLMService.get_model_config(tenant_id, llm_type, llm_name)
        self.max_length = model_config.get("max_tokens", 8192)

        self.is_tools = model_config.get("is_tools", False)
        self.verbose_tool_use = kwargs.get("verbose_tool_use")

        langfuse_keys = TenantLangfuseService.filter_by_tenant(tenant_id=tenant_id)
        self.langfuse = None
        if langfuse_keys:
            langfuse = Langfuse(public_key=langfuse_keys.public_key, secret_key=langfuse_keys.secret_key,
                                host=langfuse_keys.host)
            if langfuse.auth_check():
                self.langfuse = langfuse
                trace_id = self.langfuse.create_trace_id()
                self.trace_context = {"trace_id": trace_id}
