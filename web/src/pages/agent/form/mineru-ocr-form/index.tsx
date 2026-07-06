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
import { memo, useEffect } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { initialMinerUOCRValues } from '../../constant';
import { useFormValues } from '../../hooks/use-form-values';
import { INextOperatorForm } from '../../interface';
import useGraphStore from '../../store';
import { buildOutputList } from '../../utils/build-output-list';
import { FormWrapper } from '../components/form-wrapper';
import { Output } from '../components/output';

const FormSchema = z.object({
  file: z.any().optional(),
  mineru_host: z.string().min(1, '请输入 OCR 服务 IP 或域名'),
  mineru_port: z
    .string()
    .min(1, '请输入 OCR 服务端口')
    .regex(/^\d+$/, '端口必须为数字'),
  lang: z.string().optional(),
});

const outputList = buildOutputList(initialMinerUOCRValues.outputs);

function MinerUOCRForm({ node }: INextOperatorForm) {
  const { t } = useTranslation();
  const defaultValues = useFormValues(initialMinerUOCRValues, node);
  const { updateNodeForm } = useGraphStore((state) => state);

  const form = useForm<z.infer<typeof FormSchema>>({
    defaultValues,
    resolver: zodResolver(FormSchema),
  });

  const values = useWatch({ control: form.control });

  useEffect(() => {
    if (node?.id) {
      updateNodeForm(node.id, {
        ...form.getValues(),
        outputs: initialMinerUOCRValues.outputs,
      });
    }
  }, [form, node?.id, updateNodeForm, values]);

  return (
    <Form {...form}>
      <FormWrapper>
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
      </FormWrapper>
      <div className="p-5">
        <Output list={outputList}></Output>
      </div>
    </Form>
  );
}

export default memo(MinerUOCRForm);
