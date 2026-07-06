import { LlmModelType } from '@/constants/knowledge';
import { useComposeLlmOptionsByModelTypes } from '@/hooks/llm-hooks';
import { useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { SelectWithSearch } from '../originui/select-with-search';
import { RAGFlowFormItem } from '../ragflow-form';

export type LLMFormFieldProps = {
  options?: any[];
  name?: string;
  onValueChange?: (value: string) => void;
};

export function LLMFormField({ options, name, onValueChange }: LLMFormFieldProps) {
  const { t } = useTranslation();
  const { control } = useFormContext();

  const modelOptions = useComposeLlmOptionsByModelTypes([
    LlmModelType.Chat,
    LlmModelType.Image2text,
  ]);

  const finalOptions = options || modelOptions;
  const fieldName = name || 'llm_id';

  return (
    <RAGFlowFormItem name={fieldName} label={t('chat.model')}>
      <SelectWithSearch
        options={finalOptions}
        onChange={onValueChange}
        name={fieldName}
        control={control}
      />
    </RAGFlowFormItem>
  );
}
