import { ParseDocumentType } from '@/components/layout-recognize-form-field';
import { DEFAULT_GRAPH_RAG_CONFIG } from '@/components/parse-configuration/graphrag-defaults';
import { Button } from '@/components/ui/button';
import Divider from '@/components/ui/divider';
import { Form } from '@/components/ui/form';
import { DocumentParserType } from '@/constants/knowledge';
import { PermissionRole } from '@/constants/permission';
import { useIsKnowledgeManager } from '@/hooks/user-setting-hooks';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { TopTitle } from '../dataset-title';
import { ChunkMethodForm } from './chunk-method-form';
import { MainContainer } from './configuration-form-container';
import { formSchema } from './form-schema';
import { GeneralForm } from './general-form';
import { useFetchKnowledgeConfigurationOnMount } from './hooks';
import { SavingButton } from './saving-button';

export default function DatasetSettings() {
  const { t } = useTranslation();
  const { canAccessKnowledgeModule } = useIsKnowledgeManager();

  const form = useForm<z.infer<typeof formSchema>>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      name: '',
      parser_id: DocumentParserType.Naive,
      permission: PermissionRole.Team,
      parser_config: {
        chunk_token_num: 2000,
        layout_recognize: ParseDocumentType.MinerU,
        overlapped_percent: 10,
        auto_keywords: 5,
        auto_questions: 5,
        graphrag: DEFAULT_GRAPH_RAG_CONFIG,
      },
    },
  });
  useFetchKnowledgeConfigurationOnMount(form);
  const canManageKb = canAccessKnowledgeModule;

  async function onSubmit(data: z.infer<typeof formSchema>) {
    try {
      console.log('Form validation passed, submit data', data);
    } catch (error) {
      console.error('An error occurred during submission:', error);
    }
  }

  return (
    <section className="p-5 h-full flex flex-col">
      <TopTitle
        title={t('knowledgeDetails.configuration')}
        description={t('knowledgeConfiguration.titleDescription')}
      ></TopTitle>
      <div className="flex-1 min-h-0">
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6 ">
            <div className="w-[768px] h-[calc(100vh-240px)] pr-1 overflow-y-auto scrollbar-auto">
              <MainContainer className="text-text-secondary">
                <div className="text-base font-medium text-text-primary">
                  {t('knowledgeConfiguration.baseInfo')}
                </div>
                <GeneralForm></GeneralForm>
                <Divider />
                <div className="text-base font-medium text-text-primary">
                  {t('knowledgeConfiguration.chunkMethod')}
                </div>
                <ChunkMethodForm />
              </MainContainer>
            </div>
            {canManageKb && (
              <div className="text-right items-center flex justify-end gap-3 w-[768px]">
                <Button
                  type="reset"
                  className="bg-transparent text-color-white hover:bg-transparent border-gray-500 border-[1px]"
                  onClick={() => {
                    form.reset();
                  }}
                >
                  {t('knowledgeConfiguration.cancel')}
                </Button>
                <SavingButton></SavingButton>
              </div>
            )}
          </form>
        </Form>
      </div>
    </section>
  );
}
