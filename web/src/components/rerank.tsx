import { LlmModelType } from '@/constants/knowledge';
import { useTranslate } from '@/hooks/common-hooks';
import { useSelectLlmOptionsByModelType } from '@/hooks/llm-hooks';
import { Select as AntSelect, Form, message, Slider } from 'antd';
import { ReactNode } from 'react';
import { useCallback } from 'react';
import { useFormContext } from 'react-hook-form';
import { z } from 'zod';
import { SelectWithSearch } from './originui/select-with-search';
import { SliderInputFormField } from './slider-input-form-field';
import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from './ui/form';

type FieldType = {
  rerank_id?: string;
  top_k?: number;
  top_n?: number;
};

type SliderConfig = {
  label: string;
  tooltip?: ReactNode;
  defaultValue: number;
  min?: number;
  max: number;
  step?: number;
};

type RerankConfigProps = {
  showTopN?: boolean;
  topKConfig?: Partial<SliderConfig>;
  topNConfig?: Partial<SliderConfig>;
};

export const RerankItem = () => {
  const { t } = useTranslate('knowledgeDetails');
  const allOptions = useSelectLlmOptionsByModelType();
  const [messageApi, contextHolder] = message.useMessage();

  const handleChange = useCallback(
    (val: string) => {
      if (val) {
        messageApi.open({
          type: 'warning',
          content: t('reRankModelWaring'),
        });
      }
    },
    [messageApi, t],
  );

  return (
    <>
      {contextHolder}
      <Form.Item
        label={t('rerankModel')}
        name={'rerank_id'}
        tooltip={t('rerankTip')}
      >
        <AntSelect
          options={allOptions[LlmModelType.Rerank]}
          allowClear
          placeholder={t('rerankPlaceholder')}
          onChange={handleChange}
        />
      </Form.Item>
    </>
  );
};

export const topKSchema = {
  top_k: z.number().optional(),
};

export const initialTopKValue = {
  top_k: 30,
};

const buildDefaultTopKConfig = (
  t: ReturnType<typeof useTranslate>['t'],
): SliderConfig => ({
  label: t('topK'),
  tooltip: t('topKTip'),
  defaultValue: 30,
  min: 1,
  max: 2048,
  step: 1,
});

const buildDefaultTopNConfig = (
  t: ReturnType<typeof useTranslate>['t'],
): SliderConfig => ({
  label: t('topN'),
  tooltip: t('topNTip'),
  defaultValue: 8,
  min: 1,
  max: 30,
  step: 1,
});

const Rerank = ({
  showTopN = false,
  topKConfig,
  topNConfig,
}: RerankConfigProps) => {
  const { t } = useTranslate('knowledgeDetails');
  const resolvedTopKConfig = {
    ...buildDefaultTopKConfig(t),
    ...topKConfig,
  };
  const resolvedTopNConfig = {
    ...buildDefaultTopNConfig(t),
    ...topNConfig,
  };

  return (
    <>
      <RerankItem></RerankItem>
      <Form.Item<FieldType>
        label={resolvedTopKConfig.label}
        name={'top_k'}
        initialValue={resolvedTopKConfig.defaultValue}
        tooltip={resolvedTopKConfig.tooltip}
      >
        <Slider
          max={resolvedTopKConfig.max}
          min={resolvedTopKConfig.min}
          step={resolvedTopKConfig.step}
        />
      </Form.Item>
      {showTopN && (
        <Form.Item<FieldType>
          label={resolvedTopNConfig.label}
          name={'top_n'}
          initialValue={resolvedTopNConfig.defaultValue}
          tooltip={resolvedTopNConfig.tooltip}
        >
          <Slider
            max={resolvedTopNConfig.max}
            min={resolvedTopNConfig.min}
            step={resolvedTopNConfig.step}
          />
        </Form.Item>
      )}
    </>
  );
};

export default Rerank;

const RerankId = 'rerank_id';

function RerankFormField() {
  const form = useFormContext();
  const { t } = useTranslate('knowledgeDetails');
  const allOptions = useSelectLlmOptionsByModelType();
  const options = allOptions[LlmModelType.Rerank];

  return (
    <FormField
      control={form.control}
      name={RerankId}
      render={({ field }) => (
        <FormItem>
          <FormLabel tooltip={t('rerankTip')}>{t('rerankModel')}</FormLabel>
          <FormControl>
            <SelectWithSearch
              allowClear
              {...field}
              options={options}
            ></SelectWithSearch>
          </FormControl>
          <FormMessage />
        </FormItem>
      )}
    />
  );
}

export const rerankFormSchema = {
  [RerankId]: z.string().optional(),
  top_k: z.coerce.number().optional(),
  top_n: z.coerce.number().optional(),
};

export function RerankFormFields({
  showTopN = false,
  topKConfig,
  topNConfig,
}: RerankConfigProps) {
  const { t } = useTranslate('knowledgeDetails');
  const resolvedTopKConfig = {
    ...buildDefaultTopKConfig(t),
    ...topKConfig,
  };
  const resolvedTopNConfig = {
    ...buildDefaultTopNConfig(t),
    ...topNConfig,
  };

  return (
    <>
      <RerankFormField></RerankFormField>
      <SliderInputFormField
        name={'top_k'}
        label={resolvedTopKConfig.label}
        max={resolvedTopKConfig.max}
        min={resolvedTopKConfig.min}
        step={resolvedTopKConfig.step}
        tooltip={resolvedTopKConfig.tooltip}
        defaultValue={resolvedTopKConfig.defaultValue}
      ></SliderInputFormField>
      {showTopN && (
        <SliderInputFormField
          name={'top_n'}
          label={resolvedTopNConfig.label}
          max={resolvedTopNConfig.max}
          min={resolvedTopNConfig.min}
          step={resolvedTopNConfig.step}
          tooltip={resolvedTopNConfig.tooltip}
          defaultValue={resolvedTopNConfig.defaultValue}
        ></SliderInputFormField>
      )}
    </>
  );
}
