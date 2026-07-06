import { IAgentForm } from '@/interfaces/database/agent';
import { get } from 'lodash';
import { useContext, useMemo } from 'react';
import { Operator } from '../../constant';
import { AgentFormContext } from '../../context';

const AllowedAgentToolNames = new Set<string>([
  Operator.WatermarkRemover,
  Operator.Invoke,
  Operator.MinerUOCR,
  Operator.Calculator,
  Operator.ChartGenerator,
]);

export function useGetAgentToolNames() {
  const node = useContext(AgentFormContext);

  const toolNames = useMemo(() => {
    const tools: IAgentForm['tools'] = get(node, 'data.form.tools', []);
    return tools
      .map((x) => x.component_name)
      .filter((x) => AllowedAgentToolNames.has(x));
  }, [node]);

  return { toolNames };
}
