import { Button } from '@/components/ui/button';
import { Form } from '@/components/ui/form';
import { DatasetMetadata } from '@/constants/chat';
import { useFetchDialog, useSetDialog } from '@/hooks/use-chat-request';
import { stripNoThinkingDirective } from '@/utils/chat';
import {
  removeUselessFieldsFromValues,
  setLLMSettingEnabledValues,
} from '@/utils/form';
import { zodResolver } from '@hookform/resolvers/zod';
import { omit } from 'lodash';
import { X } from 'lucide-react';
import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useParams } from 'umi';
import { z } from 'zod';
import ChatBasicSetting from './chat-basic-settings';
import { ChatModelSettings } from './chat-model-settings';
import { ChatPromptEngine } from './chat-prompt-engine';
import { SavingButton } from './saving-button';
import { useChatSettingSchema } from './use-chat-setting-schema';

type ChatSettingsProps = { switchSettingVisible(): void };

const normalizePrompt = (value?: string) =>
  stripNoThinkingDirective(value || '').trim();

function SettingPanel({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-[#dce8ef] bg-white/86 p-4 shadow-[0_10px_28px_rgba(31,73,92,0.06)]">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-[#102a35]">{title}</h3>
        {description && (
          <p className="mt-1 text-xs leading-5 text-[#6b808c]">{description}</p>
        )}
      </div>
      {children}
    </section>
  );
}

export function ChatSettings({ switchSettingVisible }: ChatSettingsProps) {
  const formSchema = useChatSettingSchema();
  const { data } = useFetchDialog();
  const { setDialog, loading } = useSetDialog();
  const { id } = useParams();
  const { t } = useTranslation();

  type FormSchemaType = z.infer<typeof formSchema>;

  const form = useForm<FormSchemaType>({
    resolver: zodResolver(formSchema),
    shouldUnregister: true,
    defaultValues: {
      name: '',
      icon: '',
      description: '',
      kb_ids: [],
      prompt_config: {
        quote: true,
        keyword: true,
        tts: false,
        use_kg: false,
        query_optimization: true,
        multi_query: false,
        chunk_expansion: false,
        system: '',
        parameters: [],
        reasoning: false,
        cross_languages: [],
        toc_enhance: false,
      },
      top_n: 5,
      similarity_threshold: 0.2,
      vector_similarity_weight: 0.3,
      top_k: 20,
      meta_data_filter: {
        method: DatasetMetadata.Disabled,
        manual: [],
      },
    },
  });

  async function onSubmit(values: FormSchemaType) {
    const nextValues: Record<string, any> = removeUselessFieldsFromValues(
      values,
      'llm_setting.',
    );

    nextValues.prompt_config = {
      ...nextValues.prompt_config,
      system: normalizePrompt(nextValues.prompt_config?.system),
    };

    setDialog({
      ...omit(data, 'operator_permission'),
      ...nextValues,
      dialog_id: id,
    });
  }

  function onInvalid(errors: any) {
    console.log('Form validation failed:', errors);
  }

  useEffect(() => {
    const normalDefaultPrompt = normalizePrompt(t('chat.systemInitialValue'));
    const rawSystemPrompt = normalizePrompt(data.prompt_config?.system);
    const llmSettingEnabledValues = setLLMSettingEnabledValues(
      data.llm_setting,
    );

    const nextData = {
      ...data,
      ...llmSettingEnabledValues,
      prompt_config: {
        quote: true,
        keyword: true,
        tts: false,
        use_kg: false,
        query_optimization: true,
        multi_query: false,
        chunk_expansion: false,
        reasoning: false,
        parameters: [],
        ...data.prompt_config,
        system: rawSystemPrompt || normalDefaultPrompt,
      },
    };
    form.reset(nextData as FormSchemaType);
  }, [data, form, t]);

  return (
    <section className="flex w-[440px] flex-col border-l border-[#dce8ef] bg-white/92 p-5 shadow-[-16px_0_42px_rgba(31,73,92,0.08)] backdrop-blur-xl">
      <div className="flex items-center justify-between pb-4 text-base font-semibold text-[#102a35]">
        {t('chat.chatSetting')}
        <X
          className="size-4 cursor-pointer text-[#6b808c] hover:text-[#087a73]"
          onClick={switchSettingVisible}
        />
      </div>
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit(onSubmit, onInvalid)}
          className="flex-1 flex flex-col min-h-0"
        >
          <section className="min-h-0 flex-1 space-y-4 overflow-auto rounded-2xl border border-[#dce8ef] bg-[#f8fbfd] p-4">
            <SettingPanel
              title={t('chat.assistantSetting')}
              description="配置助手身份、开场白、知识库与元数据过滤。"
            >
              <ChatBasicSetting></ChatBasicSetting>
            </SettingPanel>
            <SettingPanel
              title={t('chat.promptEngine')}
              description="控制系统提示词、问题优化与检索策略开关。"
            >
              <ChatPromptEngine></ChatPromptEngine>
            </SettingPanel>
            <SettingPanel
              title={t('chat.modelSetting')}
              description="配置模型、相似度阈值、重排、召回数量与生成参数。"
            >
              <ChatModelSettings></ChatModelSettings>
            </SettingPanel>
          </section>
          <div className="space-x-3 pt-4 text-right">
            <Button
              type="button"
              variant={'outline'}
              className="rounded-xl border-[#cfe0e8] bg-white text-[#526d7a] hover:border-[#9adbd5] hover:bg-[#edf9f8] hover:text-[#087a73]"
              onClick={switchSettingVisible}
            >
              {t('chat.cancel')}
            </Button>
            <SavingButton loading={loading}></SavingButton>
          </div>
        </form>
      </Form>
    </section>
  );
}
