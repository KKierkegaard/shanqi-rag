import { RAGFlowNodeType } from '@/interfaces/database/flow';
import { isEmpty } from 'lodash';
import { useMemo } from 'react';
import { AgentDialogueMode } from '../../constant';
import { buildBeginInputListFromObject } from './utils';

export function useValues(node?: RAGFlowNodeType) {
  const defaultValues = useMemo(
    () => ({
      enablePrologue: false,
      prologue: '',
      mode: AgentDialogueMode.Task,
      inputs: [],
    }),
    [],
  );

  const values = useMemo(() => {
    const formData = node?.data?.form;

    if (isEmpty(formData)) {
      return defaultValues;
    }

    const inputs = buildBeginInputListFromObject(formData?.inputs);

    return {
      ...(formData || {}),
      enablePrologue: false,
      prologue: '',
      mode: AgentDialogueMode.Task,
      inputs,
    };
  }, [defaultValues, node?.data?.form]);

  return values;
}
