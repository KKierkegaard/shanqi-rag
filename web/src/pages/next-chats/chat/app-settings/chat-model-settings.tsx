import { EmbeddingModelFormField } from '@/components/embedding-model';
import { LlmSettingFieldItems } from '@/components/llm-setting-items/next';
import { RerankFormFields } from '@/components/rerank';
import { SimilaritySliderFormField } from '@/components/similarity-slider';
import { useTranslate } from '@/hooks/common-hooks';

export function ChatModelSettings() {
  const { t } = useTranslate('chat');

  return (
    <div className="space-y-8">
      <EmbeddingModelFormField></EmbeddingModelFormField>
      <LlmSettingFieldItems name="llm_id"></LlmSettingFieldItems>
      <SimilaritySliderFormField isTooltipShown></SimilaritySliderFormField>
      <RerankFormFields
        showTopN
        topKConfig={{
          label: t('embeddingTopK'),
          tooltip: t('embeddingTopKTip'),
          defaultValue: 20,
          max: 50,
        }}
        topNConfig={{
          label: t('topN'),
          tooltip: t('topNTip'),
          defaultValue: 5,
          max: 20,
        }}
      ></RerankFormFields>
    </div>
  );
}
