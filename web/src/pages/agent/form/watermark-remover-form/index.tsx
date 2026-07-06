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
import { initialWatermarkRemoverValues } from '../../constant';
import { useFormValues } from '../../hooks/use-form-values';
import { INextOperatorForm } from '../../interface';
import useGraphStore from '../../store';
import { buildOutputList } from '../../utils/build-output-list';
import { FormWrapper } from '../components/form-wrapper';
import { Output } from '../components/output';

const FormSchema = z.object({
  image: z.any().optional(),
  api_host: z.string().min(1, '请输入服务 IP 或域名'),
  api_port: z.string().min(1, '请输入端口').regex(/^\d+$/, '端口必须为数字'),
  timeout: z.coerce.number().min(1).optional(),
});

const outputList = buildOutputList(initialWatermarkRemoverValues.outputs);

const WatermarkRemoverForm = ({ node }: INextOperatorForm) => {
  const { t } = useTranslation();
  const formValues = useFormValues(initialWatermarkRemoverValues, node);
  const defaultValues = {
    ...formValues,
    outputs: initialWatermarkRemoverValues.outputs,
  };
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
        outputs: initialWatermarkRemoverValues.outputs,
      });
    }
  }, [form, node?.id, updateNodeForm, values]);

  return (
    <Form {...form}>
      <FormWrapper>
        <FormContainer>
          <FormField
            control={form.control}
            name="image"
            render={({ field }) => (
              <FormItem>
                <FormLabel tooltip={t('flow.watermarkRemoverImageTooltip')}>
                  {t('flow.watermarkRemoverImage')}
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
            name="api_host"
            render={({ field }) => (
              <FormItem>
                <FormLabel tooltip={t('flow.watermarkRemoverApiHostTooltip')}>
                  {t('flow.watermarkRemoverApiHost')}
                </FormLabel>
                <FormControl>
                  <Input {...field} placeholder="10.24.18.66" />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="api_port"
            render={({ field }) => (
              <FormItem>
                <FormLabel tooltip={t('flow.watermarkRemoverApiPortTooltip')}>
                  {t('flow.watermarkRemoverApiPort')}
                </FormLabel>
                <FormControl>
                  <Input {...field} placeholder="17074" />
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
};

export default memo(WatermarkRemoverForm);
