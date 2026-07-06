import { useFetchTenantInfo } from '@/hooks/user-setting-hooks';
import {
  isUsableModel,
  modelMatchesType,
  useFetchLlmList,
} from '@/hooks/llm-hooks';
import { LlmModelType } from '@/constants/knowledge';
import { IThirdOAIModel } from '@/interfaces/database/llm';
import { buildLlmUuid } from '@/utils/llm-util';
import { useMemo } from 'react';

export interface DefaultModels {
  llm_id: string;
  embd_id: string;
  rerank_id?: string;
}

/**
 * 获取默认模型配置
 * 从租户信息中获取管理员分配的默认 embedding、llm 和 rerank 模型
 */
export function useDefaultModels(): DefaultModels {
  const { data: tenantInfo } = useFetchTenantInfo();
  const llmInfo = useFetchLlmList();

  return useMemo(() => {
    const models = Object.values(llmInfo).flat();
    const resolveDefault = (
      currentId: string | undefined,
      modelType: LlmModelType,
    ) => {
      const typedModels = models.filter(
        (model: IThirdOAIModel) =>
          modelMatchesType(model, modelType) && isUsableModel(model),
      );
      if (typedModels.length === 0) return currentId || '';
      if (
        currentId &&
        typedModels.some((model: IThirdOAIModel) => buildLlmUuid(model) === currentId)
      ) {
        return currentId;
      }
      return buildLlmUuid(typedModels[0]);
    };

    return {
      llm_id: resolveDefault(tenantInfo?.llm_id, LlmModelType.Chat),
      embd_id: resolveDefault(tenantInfo?.embd_id, LlmModelType.Embedding),
      rerank_id: resolveDefault(tenantInfo?.rerank_id, LlmModelType.Rerank),
    };
  }, [llmInfo, tenantInfo?.embd_id, tenantInfo?.llm_id, tenantInfo?.rerank_id]);
}
