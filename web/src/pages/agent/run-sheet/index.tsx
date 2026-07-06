import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet';
import { useResetAgent } from '@/hooks/use-agent-request';
import { IModalProps } from '@/interfaces/common';
import { cn } from '@/lib/utils';
import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import DebugContent from '../debug-content';
import { useGetBeginNodeDataInputs } from '../hooks/use-get-begin-query';
import { useSaveGraph } from '../hooks/use-save-graph';
import { BeginQuery } from '../interface';

type RunSheetProps = Omit<IModalProps<any>, 'showModal'> & {
  showModal?: (inputs: BeginQuery[]) => void;
};

const RunSheet = ({ hideModal, showModal: showChatModal }: RunSheetProps) => {
  const { t } = useTranslation();

  const inputs = useGetBeginNodeDataInputs();

  const { saveGraph, loading: saving } = useSaveGraph();
  const { resetAgent, loading: resetting } = useResetAgent();

  const handleRunAgent = useCallback(
    async (nextValues: BeginQuery[]) => {
      const saveRet = await saveGraph();
      if (saveRet?.code !== 0) {
        return;
      }

      const resetRet = await resetAgent();
      if (resetRet?.code !== 0) {
        return;
      }

      showChatModal?.(nextValues);
      hideModal?.();
    },
    [hideModal, resetAgent, saveGraph, showChatModal],
  );

  const onOk = useCallback(
    async (nextValues: any[]) => {
      handleRunAgent(nextValues);
    },
    [handleRunAgent],
  );

  return (
    <Sheet onOpenChange={hideModal} open modal={false}>
      <SheetContent className={cn('top-20 p-2')}>
        <SheetHeader>
          <SheetTitle>
            {t('flow.input')} {t('flow.parameter')}
          </SheetTitle>
          <DebugContent
            ok={onOk}
            parameters={inputs}
            loading={saving || resetting}
          ></DebugContent>
        </SheetHeader>
      </SheetContent>
    </Sheet>
  );
};

export default RunSheet;
