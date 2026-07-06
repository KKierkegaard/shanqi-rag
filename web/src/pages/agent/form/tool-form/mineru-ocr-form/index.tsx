import { FormContainer } from '@/components/form-container';
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form';
import { Input } from '@/components/ui/input';
import { FileUploadDirectUpload } from '@/pages/agent/debug-content/uploader';
import { zodResolver } from '@hookform/resolvers/zod';
import { memo } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { useValues } from '../use-values';
import { useWatchFormChange } from '../use-watch-change';

const FormSchema = z.object({
  file: z.any().optional(),
  mineru_host: z.string().min(1, '请输入 MinerU 服务 IP 或域名'),
  mineru_port: z
    .string()
    .min(1, '请输入 MinerU 服务端口')
    .regex(/^\d+$/, '端口必须为数字'),
  lang: z.string().optional(),
});

function MinerUOCRForm() {
  const { t } = useTranslation();
  const values = useValues();

  const form = useForm<z.infer<typeof FormSchema>>({
    defaultValues: values as any,
    resolver: zodResolver(FormSchema),
  });

  useWatchFormChange(form);

  return (
    <Form {...form}>
      <FormContainer>
        <FormField
          control={form.control}
          name="file"
          render={({ field }) => (
            <FormItem>
              <FormLabel tooltip={t('flow.minerUOCRFileTooltip')}>
                {t('flow.minerUOCRFile')}
              </FormLabel>
              <FormControl>
                <FileUploadDirectUpload
                  value={field.value || {}}
                  onChange={(value) => field.onChange(value)}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="mineru_host"
          render={({ field }) => (
            <FormItem>
              <FormLabel tooltip={t('flow.minerUOCRHostTooltip')}>
                {t('flow.minerUOCRHost')}
              </FormLabel>
              <FormControl>
                <Input {...field} placeholder="127.0.0.1" />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="mineru_port"
          render={({ field }) => (
            <FormItem>
              <FormLabel tooltip={t('flow.minerUOCRPortTooltip')}>
                {t('flow.minerUOCRPort')}
              </FormLabel>
              <FormControl>
                <Input {...field} placeholder="8005" />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      </FormContainer>
    </Form>
  );
}

export default memo(MinerUOCRForm);
