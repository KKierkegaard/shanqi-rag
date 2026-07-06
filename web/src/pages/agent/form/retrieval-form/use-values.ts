import { RAGFlowNodeType } from '@/interfaces/database/flow';
import { isEmpty } from 'lodash';
import { useMemo } from 'react';
import { initialRetrievalValues } from '../../constant';

export function enableRetrievalRecallBoosts<T extends Record<string, any>>(
  values: T,
) {
  const { refine_multiturn, ...rest } = values;
  return {
    ...rest,
    keyword: true,
    query_optimization: true,
    multi_query: false,
    chunk_expansion: false,
    use_kg: false,
  };
}

export function useValues(node?: RAGFlowNodeType) {
  const defaultValues = useMemo(
    () => enableRetrievalRecallBoosts({ ...initialRetrievalValues }),
    [],
  );

  const values = useMemo(() => {
    const formData = node?.data?.form;

    if (isEmpty(formData)) {
      return defaultValues;
    }

    return enableRetrievalRecallBoosts({
      ...defaultValues,
      ...formData,
    });
  }, [defaultValues, node?.data?.form]);

  return values;
}
