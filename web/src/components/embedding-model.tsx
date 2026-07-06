import { LlmModelType } from '@/constants/knowledge';
import { useSelectLlmOptionsByModelType } from '@/hooks/llm-hooks';
import { Select as AntSelect, Form } from 'antd';
import { useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { SelectWithSearch } from './originui/select-with-search';
import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from './ui/form';

export const EmbeddingId = 'embd_id';

export const embeddingFormSchema = {
  [EmbeddingId]: z.string().optional(),
};

export function EmbeddingModelItem() {
  const { t } = useTranslation();
  const allOptions = useSelectLlmOptionsByModelType();
  const label = t(
    ['knowledgeDetails.embeddingModel', 'setting.embeddingModel'],
    {
      defaultValue: 'Embedding model',
    },
  );
  const placeholder = t(
    [
      'knowledgeDetails.embeddingModelPlaceholder',
      'setting.selectModelPlaceholder',
    ],
    {
      defaultValue: 'Please select an embedding model',
    },
  );

  return (
    <Form.Item label={label} name={EmbeddingId}>
      <AntSelect
        options={allOptions[LlmModelType.Embedding]}
        allowClear
        placeholder={placeholder}
      />
    </Form.Item>
  );
}

export function EmbeddingModelFormField() {
  const form = useFormContext();
  const { t } = useTranslation();
  const allOptions = useSelectLlmOptionsByModelType();
  const options = allOptions[LlmModelType.Embedding];
  const label = t(
    ['knowledgeDetails.embeddingModel', 'setting.embeddingModel'],
    {
      defaultValue: 'Embedding model',
    },
  );
  const placeholder = t(
    [
      'knowledgeDetails.embeddingModelPlaceholder',
      'setting.selectModelPlaceholder',
    ],
    {
      defaultValue: 'Please select an embedding model',
    },
  );

  return (
    <FormField
      control={form.control}
      name={EmbeddingId}
      render={({ field }) => (
        <FormItem>
          <FormLabel>{label}</FormLabel>
          <FormControl>
            <SelectWithSearch
              allowClear
              {...field}
              options={options}
              placeholder={placeholder}
            ></SelectWithSearch>
          </FormControl>
          <FormMessage />
        </FormItem>
      )}
    />
  );
}
