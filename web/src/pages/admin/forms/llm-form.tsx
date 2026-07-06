import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';

interface LLMFormData {
  factory: string;
  model_type: string;
  model_name: string;
  api_key: string;
  base_url: string;
  max_tokens: number;
}

interface LLMFormProps {
  id: string;
  form: ReturnType<typeof useLLMForm>['form'];
  onSubmit?: (data: LLMFormData) => void;
  onFactoryChange?: (factory: string) => void;
}

export const AVAILABLE_FACTORIES = [
  { value: 'tongyiqianwen', labelKey: 'admin.factoryTongyiqianwen' },
  { value: 'ollama', labelKey: 'admin.factoryOllama' },
  { value: 'vllm', labelKey: 'admin.factoryVllm' },
  { value: 'gpushack', labelKey: 'admin.factoryGpushack' },
];

export const MODEL_TYPES = [
  { value: 'llm', labelKey: 'admin.modelTypeLlm' },
  { value: 'embedding', labelKey: 'admin.modelTypeEmbedding' },
  { value: 'rerank', labelKey: 'admin.modelTypeRerank' },
];

export const LOCAL_FACTORIES = ['ollama', 'vllm', 'gpushack'];

export const buildLLMFormSchema = (factory: string) => {
  const isLocalFactory = LOCAL_FACTORIES.includes(factory);

  return z.object({
    factory: z.string().min(1),
    model_type: z.string().min(1),
    model_name: z.string().min(1),
    // 通义千问：API Key 必填，API 地址可选
    // 本地部署厂商：API 地址必填，API Key 可选（例如 vLLM 开启了 --api-key）
    api_key: isLocalFactory
      ? z.string().optional()
      : z.string().min(1, 'API Key 不能为空'),
    base_url: isLocalFactory
      ? z.string().min(1, 'API地址不能为空')
      : z.string().optional(),
    max_tokens: z.coerce.number().min(1).max(1000000),
  });
};

export const useLLMForm = (defaultFactory = 'tongyiqianwen') => {
  const [factory, setFactory] = useState(defaultFactory);
  const schema = useMemo(() => buildLLMFormSchema(factory), [factory]);

  const form = useForm<LLMFormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      factory: defaultFactory,
      model_type: 'llm',
      model_name: '',
      api_key: '',
      base_url: '',
      max_tokens: 4096,
    },
  });

  useEffect(() => {
    form.register('factory');
  }, []);

  const handleFactoryChange = (value: string) => {
    setFactory(value);
    form.setValue('factory', value);
    form.setValue('api_key', '');
    form.setValue('base_url', '');
    form.trigger(['api_key', 'base_url']);
  };

  const setFactoryValue = (value: string) => {
    setFactory(value);
    form.setValue('factory', value);
  };

  return { form, handleFactoryChange, setFactoryValue };
};

export const LLMForm = ({ id, form, onSubmit, onFactoryChange }: LLMFormProps) => {
  const { t } = useTranslation();
  const currentFactory = form.watch('factory');
  const isLocalFactory = LOCAL_FACTORIES.includes(currentFactory);

  return (
    <Form {...form}>
      <form id={id} onSubmit={form.handleSubmit(onSubmit ?? (() => {}))} className="space-y-6">
        <FormField
          control={form.control}
          name="factory"
          render={({ field }) => (
            <FormItem>
              <FormLabel className="text-sm font-medium">
                {t('admin.llmFactory')}
              </FormLabel>
              <FormControl>
                <Select
                  value={field.value}
                  onValueChange={(value) => {
                    field.onChange(value);
                    onFactoryChange?.(value);
                  }}
                >
                  <SelectTrigger className="w-full h-10">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-bg-base">
                    <SelectGroup>
                      {AVAILABLE_FACTORIES.map((f) => (
                        <SelectItem key={f.value} value={f.value}>
                          {t(f.labelKey)}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="model_type"
          render={({ field }) => (
            <FormItem>
              <FormLabel className="text-sm font-medium">
                {t('admin.llmModelType')}
              </FormLabel>
              <FormControl>
                <Select
                  value={field.value}
                  onValueChange={field.onChange}
                >
                  <SelectTrigger className="w-full h-10">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-bg-base">
                    <SelectGroup>
                      {MODEL_TYPES.map((m) => (
                        <SelectItem key={m.value} value={m.value}>
                          {t(m.labelKey)}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="model_name"
          render={({ field }) => (
            <FormItem>
              <FormLabel className="text-sm font-medium">
                {t('admin.llmModelName')}
              </FormLabel>
              <FormControl>
                <Input
                  placeholder={t('admin.llmModelName')}
                  className="mt-2 px-3 h-10 bg-bg-input border-border-button"
                  {...field}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        {/* API 地址字段：仅本地部署厂商显示 */}
        {isLocalFactory && (
          <FormField
            control={form.control}
            name="base_url"
            render={({ field }) => (
              <FormItem>
                <FormLabel className="text-sm font-medium">
                  {t('admin.llmBaseUrl')}
                </FormLabel>
                <FormControl>
                  <Input
                    placeholder="http://localhost:8000"
                    className="mt-2 px-3 h-10 bg-bg-input border-border-button"
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
        )}

        <FormField
          control={form.control}
          name="api_key"
          render={({ field }) => (
            <FormItem>
              <FormLabel className="text-sm font-medium">
                {t('admin.llmApiKey')}
                {isLocalFactory ? ` (${t('common.optional')})` : ''}
              </FormLabel>
              <FormControl>
                <Input
                  placeholder={isLocalFactory ? '可选：本地服务 API Key' : '输入您的 DashScope API Key'}
                  type="password"
                  className="mt-2 px-3 h-10 bg-bg-input border-border-button"
                  {...field}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="max_tokens"
          render={({ field }) => (
            <FormItem>
              <FormLabel className="text-sm font-medium">
                {t('admin.llmMaxTokens')}
              </FormLabel>
              <FormControl>
                <Input
                  placeholder="4096"
                  type="number"
                  min={1}
                  className="mt-2 px-3 h-10 bg-bg-input border-border-button"
                  {...field}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      </form>
    </Form>
  );
};
