import { Collapse } from '@/components/collapse';
import { FormContainer } from '@/components/form-container';
import { KnowledgeBaseFormField } from '@/components/knowledge-base-item';
import { MetadataFilter } from '@/components/metadata-filter';
import { RerankFormFields } from '@/components/rerank';
import { SimilaritySliderFormField } from '@/components/similarity-slider';
import { SwitchFormField } from '@/components/switch-fom-field';
import { Form } from '@/components/ui/form';
import { UseKnowledgeGraphFormField } from '@/components/use-knowledge-graph-item';
import { zodResolver } from '@hookform/resolvers/zod';
import { t } from 'i18next';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { DescriptionField } from '../../components/description-field';
import { FormWrapper } from '../../components/form-wrapper';
import {
  EmptyResponseField,
  RetrievalPartialSchema,
} from '../../retrieval-form/next';
import { useValues } from '../use-values';
import { useWatchFormChange } from '../use-watch-change';

export const FormSchema = z.object({
  ...RetrievalPartialSchema,
  description: z.string().optional(),
});

const RetrievalForm = () => {
  const defaultValues = useValues();

  const form = useForm({
    defaultValues: defaultValues,
    resolver: zodResolver(FormSchema),
  });

  useWatchFormChange(form);

  return (
    <Form {...form}>
      <FormWrapper>
        <FormContainer>
          <DescriptionField></DescriptionField>
          <KnowledgeBaseFormField showVariable></KnowledgeBaseFormField>
        </FormContainer>
        <Collapse title={<div>{t('flow.advancedSettings')}</div>}>
          <FormContainer>
            <SimilaritySliderFormField
              vectorSimilarityWeightName="keywords_similarity_weight"
              isTooltipShown
            ></SimilaritySliderFormField>
            <RerankFormFields
              showTopN
              topKConfig={{
                label: t('chat.embeddingTopK'),
                tooltip: t('chat.embeddingTopKTip'),
                defaultValue: 20,
                max: 50,
              }}
              topNConfig={{
                label: t('chat.topN'),
                tooltip: t('chat.topNTip'),
                defaultValue: 5,
                max: 20,
              }}
            ></RerankFormFields>
            <MetadataFilter canReference></MetadataFilter>
            <EmptyResponseField></EmptyResponseField>
            <SwitchFormField
              name="query_optimization"
              label={t('chat.queryOptimization')}
              tooltip={t('chat.queryOptimizationTip')}
            ></SwitchFormField>
            <SwitchFormField
              name="multi_query"
              label={t('chat.multiQuery')}
              tooltip={t('chat.multiQueryTip')}
            ></SwitchFormField>
            <SwitchFormField
              name="chunk_expansion"
              label={t('chat.chunkExpansion')}
              tooltip={t('chat.chunkExpansionTip')}
            ></SwitchFormField>
            <SwitchFormField
              name="keyword"
              label={t('chat.keyword')}
              tooltip={t('chat.keywordTip')}
            ></SwitchFormField>
            <UseKnowledgeGraphFormField name="use_kg"></UseKnowledgeGraphFormField>
          </FormContainer>
        </Collapse>
      </FormWrapper>
    </Form>
  );
};

export default RetrievalForm;
