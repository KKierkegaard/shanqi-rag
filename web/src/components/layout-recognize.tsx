import { ParseDocumentType } from '@/components/layout-recognize-form-field';
import { useTranslate } from '@/hooks/common-hooks';
import { Form, Select } from 'antd';
import { useMemo } from 'react';

/** 与知识库配置页一致：PDF 解析器仅 DeepDOC / MinerU / FireredOCR */
const LayoutRecognize = () => {
  const { t } = useTranslate('knowledgeDetails');

  const options = useMemo(
    () => [
      { label: ParseDocumentType.DeepDOC, value: ParseDocumentType.DeepDOC },
      { label: ParseDocumentType.MinerU, value: ParseDocumentType.MinerU },
      { label: ParseDocumentType.FireredOCR, value: ParseDocumentType.FireredOCR },
    ],
    [],
  );

  return (
    <Form.Item
      name={['parser_config', 'layout_recognize']}
      label={t('layoutRecognize')}
      initialValue={ParseDocumentType.MinerU}
      tooltip={t('layoutRecognizeTip')}
    >
      <Select options={options} popupMatchSelectWidth={false} />
    </Form.Item>
  );
};

export default LayoutRecognize;
