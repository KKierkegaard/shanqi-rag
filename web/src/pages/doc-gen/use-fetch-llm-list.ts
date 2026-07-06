import { useQuery } from '@tanstack/react-query';
import userService from '@/services/user-service';

export interface LlmInfo {
  llm_id: string;  // 格式: llm_name@fid
  llm_name: string;
  fid: string;
  available: boolean;
}

/**
 * 获取用户可用的LLM模型列表（Chat类型）
 * 用于文档生成页面
 */
export const useFetchLlmList = () => {
  const { data, isLoading } = useQuery({
    queryKey: ['doc-gen-llm-list'],
    queryFn: async () => {
      const res = await userService.llm_list({});
      if (res?.data?.data) {
        // 转换为扁平数组格式，只保留 Chat 类型模型
        const llmMap = res.data.data;
        const llmArray: LlmInfo[] = [];
        
        Object.entries(llmMap).forEach(([, models]) => {
          if (Array.isArray(models)) {
            models.forEach((model: any) => {
              // 只保留 Chat 类型且可用的模型
              if (model.available && model.status === '1' && 
                  (model.model_type === 'chat' || model.model_type?.includes('chat'))) {
                const fid = model.fid || model.llm_factory || '';
                if (!fid) {
                  return;
                }
                // llm_id 格式与系统其他页面保持一致：llm_name@fid
                const llmId = `${model.llm_name}@${fid}`;
                llmArray.push({
                  llm_id: llmId,
                  llm_name: model.llm_name,
                  fid,
                  available: model.available
                });
              }
            });
          }
        });
        
        return llmArray;
      }
      return [];
    },
    staleTime: 5 * 60 * 1000, // 5分钟内不刷新
  });

  return { data: data || [], loading: isLoading };
};
