import { FormContainer } from '@/components/form-container';
import { LargeModelFormField } from '@/components/large-model-form-field';
import { Form } from '@/components/ui/form';
import { zodResolver } from '@hookform/resolvers/zod';
import { memo, useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { initialQueryRewriterValues } from '../../constant';
import { useFormValues } from '../../hooks/use-form-values';
import { INextOperatorForm } from '../../interface';
import useGraphStore from '../../store';
import { buildOutputList } from '../../utils/build-output-list';
import { FormWrapper } from '../components/form-wrapper';
import { Output } from '../components/output';
import { QueryVariable } from '../components/query-variable';

const FormSchema = z.object({
  query: z.string().optional(),
  llm_id: z.string().min(1, '请选择模型'),
  max_length: z.number().min(1).max(1000),
});

const outputList = buildOutputList(initialQueryRewriterValues.outputs);

const QueryRewriterForm = ({ node }: INextOperatorForm) => {
  const defaultValues = useFormValues(initialQueryRewriterValues, node);

  const form = useForm<z.infer<typeof FormSchema>>({
    defaultValues,
    resolver: zodResolver(FormSchema),
  });

  const { updateNodeForm } = useGraphStore((state) => state);

  // 自定义的 useWatchFormChange，确保 outputs 被保存
  useEffect(() => {
    if (node?.id && form) {
      const values = form.getValues();
      updateNodeForm(node.id, {
        ...values,
        outputs: initialQueryRewriterValues.outputs,
      });
    }
  }, [form?.formState.isDirty, node?.id, updateNodeForm]);

  return (
    <Form {...form}>
      <FormWrapper>
        <FormContainer>
          <QueryVariable></QueryVariable>
          <LargeModelFormField></LargeModelFormField>
        </FormContainer>
      </FormWrapper>
      <div className="p-5">
        <Output list={outputList}></Output>
      </div>
    </Form>
  );
};

export default memo(QueryRewriterForm);
