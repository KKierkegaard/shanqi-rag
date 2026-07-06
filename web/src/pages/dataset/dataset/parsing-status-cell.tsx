import { ConfirmDeleteDialog } from '@/components/confirm-delete-dialog';
import { IconFontFill } from '@/components/icon-font';
import { Progress } from '@/components/ui/progress';
import { Separator } from '@/components/ui/separator';
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip';
import { IDocumentInfo } from '@/interfaces/database/document';
import { CircleX } from 'lucide-react';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { DocumentType, RunningStatus } from './constant';
import { ParsingCard } from './parsing-card';
import { useHandleRunDocumentByIds } from './use-run-document';
import { isParserRunning } from './utils';

const IconMap = {
  [RunningStatus.UNSTART]: (
    <IconFontFill name="play" className="text-accent-primary" />
  ),
  [RunningStatus.RUNNING]: (
    <CircleX size={14} color="rgba(var(--state-error))" />
  ),
  [RunningStatus.CANCEL]: (
    <IconFontFill name="reparse" className="text-accent-primary" />
  ),
  [RunningStatus.DONE]: (
    <IconFontFill name="reparse" className="text-accent-primary" />
  ),
  [RunningStatus.FAIL]: (
    <IconFontFill name="reparse" className="text-accent-primary" />
  ),
};

export function ParsingStatusCell({
  record,
  showLog,
  canManageKb,
}: {
  record: IDocumentInfo;
  showLog: (record: IDocumentInfo) => void;
  canManageKb: boolean;
}) {
  const { t } = useTranslation();
  const {
    run,
    parser_id,
    pipeline_id,
    pipeline_name,
    progress,
    chunk_num,
    id,
  } = record;
  const operationIcon = IconMap[run];
  const p = Number((progress * 100).toFixed(2));
  const { handleRunDocumentByIds } = useHandleRunDocumentByIds(id);
  const isRunning = isParserRunning(run);
  const isZeroChunk = chunk_num === 0;

  const handleOperationIconClick =
    (shouldDelete: boolean = false) =>
    () => {
      handleRunDocumentByIds(record.id, isRunning, shouldDelete);
    };

  const showParse = useMemo(() => {
    return record.type !== DocumentType.Virtual;
  }, [record]);

  const handleShowLog = (r: IDocumentInfo) => {
    showLog(r);
  };

  const parserLabel =
    pipeline_id
      ? pipeline_name || pipeline_id
      : parser_id === 'naive'
        ? 'general'
        : parser_id;

  return (
    <section className="flex gap-8 items-center">
      <div className="text-ellipsis w-[100px] flex items-center justify-between">
        <Tooltip>
          <TooltipTrigger asChild>
            <div className="border-none truncate max-w-32 px-2 py-1 rounded-sm">
              {parserLabel}
            </div>
          </TooltipTrigger>
          <TooltipContent>
            <p>{parserLabel}</p>
          </TooltipContent>
        </Tooltip>
      </div>

      {showParse && (
        <div className="flex items-center gap-3">
          {canManageKb && <Separator orientation="vertical" className="h-2.5" />}
          {!isParserRunning(run) && canManageKb && (
            <ConfirmDeleteDialog
              title={t('knowledgeDetails.redo', { chunkNum: chunk_num })}
              hidden={isZeroChunk || isRunning}
              onOk={handleOperationIconClick(true)}
              onCancel={handleOperationIconClick(false)}
            >
              <div
                className="cursor-pointer flex items-center gap-3"
                onClick={
                  isZeroChunk || isRunning
                    ? handleOperationIconClick(false)
                    : () => {}
                }
              >
                {!isParserRunning(run) && operationIcon}
              </div>
            </ConfirmDeleteDialog>
          )}
          {isParserRunning(run) ? (
            <>
              <div
                className="flex items-center gap-1 cursor-pointer"
                onClick={() => handleShowLog(record)}
              >
                <Progress value={p} className="h-1 flex-1 min-w-10" />
                {p}%
              </div>
              {canManageKb && (
                <div
                  className="cursor-pointer flex items-center gap-3"
                  onClick={
                    isZeroChunk || isRunning
                      ? handleOperationIconClick(false)
                      : () => {}
                  }
                >
                  {operationIcon}
                </div>
              )}
            </>
          ) : (
            <ParsingCard
              record={record}
              handleShowLog={handleShowLog}
            ></ParsingCard>
          )}
        </div>
      )}
    </section>
  );
}
