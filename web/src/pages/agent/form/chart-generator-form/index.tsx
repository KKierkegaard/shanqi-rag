import { FormContainer } from '@/components/form-container';
import { LargeModelFormField } from '@/components/large-model-form-field';
import { Form } from '@/components/ui/form';
import { zodResolver } from '@hookform/resolvers/zod';
import { memo, useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { initialChartGeneratorValues } from '../../constant';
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
});

const outputList = buildOutputList(initialChartGeneratorValues.outputs);

function ChartGeneratorForm({ node }: INextOperatorForm) {
  const formValues = useFormValues(initialChartGeneratorValues, node);
  const defaultValues = {
    ...formValues,
    outputs: initialChartGeneratorValues.outputs,
  };
  const { updateNodeForm } = useGraphStore((state) => state);

  const form = useForm<z.infer<typeof FormSchema>>({
    defaultValues,
    resolver: zodResolver(FormSchema),
  });

  useEffect(() => {
    if (node?.id) {
      updateNodeForm(node.id, {
        ...form.getValues(),
        outputs: initialChartGeneratorValues.outputs,
      });
    }
  }, [form, form?.formState.isDirty, node?.id, updateNodeForm]);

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
}

export default memo(ChartGeneratorForm);
