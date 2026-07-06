import { ButtonLoading } from '@/components/ui/button';
import { normalizeGraphRagConfig } from '@/components/parse-configuration/graphrag-defaults';
import { useUpdateKnowledge } from '@/hooks/use-knowledge-request';
import { useMemo } from 'react';
import { useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useParams } from 'umi';

export function GeneralSavingButton() {
  const form = useFormContext();
  const { saveKnowledgeConfiguration, loading: submitLoading } =
    useUpdateKnowledge();
  const { id: kb_id } = useParams();
  const { t } = useTranslation();

  const defaultValues = useMemo(
    () => form.formState.defaultValues ?? {},
    [form.formState.defaultValues],
  );
  const parser_id = defaultValues['parser_id'];
  const sanitizeParserConfig = (
    parserConfig: Record<string, any> | undefined,
  ) => {
    if (!parserConfig) {
      return { delimiter: '' };
    }
    const nextParserConfig = { ...parserConfig };
    delete nextParserConfig['tag_kb_ids'];
    delete nextParserConfig['topn_tags'];
    nextParserConfig.delimiter = '';
    nextParserConfig.graphrag = normalizeGraphRagConfig(
      nextParserConfig.graphrag,
    );
    return nextParserConfig;
  };

  return (
    <ButtonLoading
      type="button"
      loading={submitLoading}
      onClick={() => {
        (async () => {
          let isValidate = await form.trigger('name');
          const { name, description, avatar } = form.getValues();
          const parser_config = sanitizeParserConfig(
            form.getValues('parser_config'),
          );

          if (isValidate) {
            saveKnowledgeConfiguration({
              kb_id,
              parser_id,
              name,
              description,
              avatar,
              parser_config,
            });
          }
        })();
      }}
    >
      {t('knowledgeConfiguration.save')}
    </ButtonLoading>
  );
}

export function SavingButton() {
  const { saveKnowledgeConfiguration, loading: submitLoading } =
    useUpdateKnowledge();
  const form = useFormContext();
  const { id: kb_id } = useParams();
  const { t } = useTranslation();
  const sanitizeParserConfig = (
    parserConfig: Record<string, any> | undefined,
  ) => {
    if (!parserConfig) {
      return { delimiter: '' };
    }
    const nextParserConfig = { ...parserConfig };
    delete nextParserConfig['tag_kb_ids'];
    delete nextParserConfig['topn_tags'];
    nextParserConfig.delimiter = '';
    nextParserConfig.graphrag = normalizeGraphRagConfig(
      nextParserConfig.graphrag,
    );
    return nextParserConfig;
  };

  return (
    <ButtonLoading
      loading={submitLoading}
      onClick={() => {
        (async () => {
          try {
            let beValid = await form.formControl.trigger();
            if (beValid) {
              form.handleSubmit(async (values) => {
                console.log('saveKnowledgeConfiguration: ', values);
                delete values['parseType'];
                delete values['permission'];
                delete values['pagerank'];
                values.parser_config = sanitizeParserConfig(values.parser_config);
                // delete values['avatar'];
                await saveKnowledgeConfiguration({
                  kb_id,
                  ...values,
                });
              })();
            }
          } catch (e) {
            console.log(e);
          } finally {
          }
        })();
      }}
    >
      {t('knowledgeConfiguration.save')}
    </ButtonLoading>
  );
}
