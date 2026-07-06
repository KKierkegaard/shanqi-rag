import {
  AutoKeywordsItem,
  AutoQuestionsItem,
} from '@/components/auto-keywords-item';
import { DatasetConfigurationContainer } from '@/components/dataset-configuration-container';
import MaxTokenNumber from '@/components/max-token-number';
import { OverlappedPercentFormField } from '@/components/overlapped-percent-form-field';
import { EmbeddingModelItem } from './common-item';

export function NaiveConfiguration() {
  return (
    <section className="space-y-4 mb-4">
      <DatasetConfigurationContainer>
        <EmbeddingModelItem></EmbeddingModelItem>
        <MaxTokenNumber></MaxTokenNumber>
        <OverlappedPercentFormField></OverlappedPercentFormField>
      </DatasetConfigurationContainer>
      <DatasetConfigurationContainer>
        <AutoKeywordsItem></AutoKeywordsItem>
        <AutoQuestionsItem></AutoQuestionsItem>
      </DatasetConfigurationContainer>
    </section>
  );
}
