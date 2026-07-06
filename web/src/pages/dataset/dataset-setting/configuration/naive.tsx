import {
  AutoKeywordsFormField,
  AutoQuestionsFormField,
} from '@/components/auto-keywords-form-field';
import { LayoutRecognizeFormField } from '@/components/layout-recognize-form-field';
import { MaxTokenNumberFormField } from '@/components/max-token-number-from-field';
import { OverlappedPercentFormField } from '@/components/overlapped-percent-form-field';
import { EmbeddingModelItem } from './common-item';
import {
  ConfigurationFormContainer,
  MainContainer,
} from '../configuration-form-container';

export function NaiveConfiguration() {
  return (
    <MainContainer>
      <ConfigurationFormContainer>
        <EmbeddingModelItem line={2}></EmbeddingModelItem>
        <LayoutRecognizeFormField></LayoutRecognizeFormField>
        <OverlappedPercentFormField />
        <MaxTokenNumberFormField max={8192}></MaxTokenNumberFormField>
      </ConfigurationFormContainer>
      <ConfigurationFormContainer>
        <AutoKeywordsFormField></AutoKeywordsFormField>
        <AutoQuestionsFormField></AutoQuestionsFormField>
      </ConfigurationFormContainer>
    </MainContainer>
  );
}
