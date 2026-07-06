import { DocumentParserType } from '@/constants/knowledge';
import { Form } from 'antd';
import { useEffect } from 'react';
import { normalizeGraphRagConfig } from './graphrag-defaults';

const excludedTagParseMethods = [
  DocumentParserType.Table,
  DocumentParserType.KnowledgeGraph,
  DocumentParserType.Tag,
];

export const showTagItems = (parserId: DocumentParserType) => {
  return !excludedTagParseMethods.includes(parserId);
};

export const excludedParseMethods = [
  DocumentParserType.Table,
  DocumentParserType.Resume,
  DocumentParserType.Picture,
  DocumentParserType.KnowledgeGraph,
  DocumentParserType.Qa,
  DocumentParserType.Tag,
];

export const showGraphRagItems = (parserId: DocumentParserType | undefined) => {
  return !excludedParseMethods.some((x) => x === parserId);
};

type GraphRagItemsProps = {
  marginBottom?: boolean;
};

// The three types "table", "resume" and "one" do not display this configuration.
const GraphRagItems = (props: GraphRagItemsProps) => {
  void props;
  const form = Form.useFormInstance();

  useEffect(() => {
    const parserConfig = form.getFieldValue(['parser_config']) || {};
    form.setFieldsValue({
      parser_config: {
        ...parserConfig,
        graphrag: normalizeGraphRagConfig(parserConfig.graphrag),
      },
    });
  }, [form]);

  return null;
};

export default GraphRagItems;
