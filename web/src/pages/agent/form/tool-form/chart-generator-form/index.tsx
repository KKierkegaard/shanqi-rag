import { FormContainer } from '@/components/form-container';
import { LargeModelFormField } from '@/components/large-model-form-field';
import { Form } from '@/components/ui/form';
import { zodResolver } from '@hookform/resolvers/zod';
import { memo } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { useValues } from '../use-values';
import { useWatchFormChange } from '../use-watch-change';

const FormSchema = z.object({
  llm_id: z.string().min(1, '请选择模型'),
});

function ChartGeneratorForm() {
  const values = useValues();

  const form = useForm<z.infer<typeof FormSchema>>({
    defaultValues: values as any,
    resolver: zodResolver(FormSchema),
  });

  useWatchFormChange(form);

  return (
    <Form {...form}>
      <FormContainer>
        <LargeModelFormField></LargeModelFormField>
      </FormContainer>
    </Form>
  );
}

export default memo(ChartGeneratorForm);
