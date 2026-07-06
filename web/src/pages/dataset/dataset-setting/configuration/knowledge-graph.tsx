import { normalizeGraphRagConfig } from '@/components/parse-configuration/graphrag-defaults';
import { useEffect } from 'react';
import { useFormContext } from 'react-hook-form';

export function KnowledgeGraphConfiguration() {
  const form = useFormContext();

  useEffect(() => {
    const parserConfig = form.getValues('parser_config') || {};
    form.setValue(
      'parser_config.graphrag',
      normalizeGraphRagConfig(parserConfig.graphrag),
      { shouldDirty: false },
    );
  }, [form]);

  return null;
}
