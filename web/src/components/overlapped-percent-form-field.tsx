import { FormLayout } from '@/constants/form';
import { useTranslate } from '@/hooks/common-hooks';
import { SliderInputFormField } from './slider-input-form-field';

export function OverlappedPercentFormField() {
  const { t } = useTranslate('knowledgeConfiguration');

  return (
    <SliderInputFormField
      name={'parser_config.overlapped_percent'}
      label={t('overlappedPercent')}
      tooltip={t('overlappedPercentTip')}
      max={90}
      min={0}
      defaultValue={10}
      layout={FormLayout.Horizontal}
    ></SliderInputFormField>
  );
}
