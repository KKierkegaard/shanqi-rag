import { buildKnowledgeBaseOption } from '@/components/knowledge-base-item';
import { KnowledgeBasePreview } from '@/components/knowledge-base-preview';
import { RAGFlowAvatar } from '@/components/ragflow-avatar';
import { MultiSelect } from '@/components/ui/multi-select';
import { useFetchKnowledgeList } from '@/hooks/knowledge-hooks';
import { useSetDialog } from '@/hooks/use-chat-request';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

interface KnowledgeBaseSelectorProps {
  dialogId?: string;
  currentKbIds?: string[];
}

export function KnowledgeBaseSelector({
  dialogId,
  currentKbIds = [],
}: KnowledgeBaseSelectorProps) {
  const { t } = useTranslation();
  const { list: knowledgeList } = useFetchKnowledgeList(true);
  const { setDialog, loading } = useSetDialog();

  const options = useMemo(() => {
    const duplicatedNameMap = knowledgeList.reduce<Record<string, number>>(
      (acc, knowledgeBase) => {
        acc[knowledgeBase.name] = (acc[knowledgeBase.name] || 0) + 1;
        return acc;
      },
      {},
    );

    return knowledgeList.map((kb) => {
      const option = buildKnowledgeBaseOption(kb, duplicatedNameMap, t);

      return {
        label: option.label,
        value: kb.id,
        suffix: option.suffix,
        icon: () => (
          <RAGFlowAvatar
            className="mr-2 size-4"
            avatar={kb.avatar}
            name={kb.name}
          />
        ),
      };
    });
  }, [knowledgeList, t]);

  const handleKnowledgeChange = (kbIds: string[]) => {
    if (!dialogId) {
      return;
    }

    setDialog({
      dialog_id: dialogId,
      kb_ids: kbIds,
    });
  };

  return (
    <div className="flex items-center gap-3 border-b border-[#dce8ef] bg-[#f8fbfd]/86 px-5 py-3">
      <span className="whitespace-nowrap rounded-full bg-white px-3 py-1 text-sm font-medium text-[#526d7a] shadow-sm ring-1 ring-[#dce8ef]">
        {t('chat.knowledgeBase')}:
      </span>
      <KnowledgeBasePreview
        knowledgeList={knowledgeList}
        selectedKbIds={currentKbIds}
      />
      <div className="min-w-0 flex-1 max-w-[420px]">
        <MultiSelect
          key={[...currentKbIds].sort().join(',')}
          options={options}
          onValueChange={handleKnowledgeChange}
          placeholder={t('chat.knowledgeBasesMessage')}
          variant="inverted"
          maxCount={3}
          defaultValue={currentKbIds}
          value={currentKbIds}
          disabled={loading}
          className="h-8 min-h-8 rounded-full border-[#cfe0e8] bg-white px-2 shadow-sm"
          showSelectAll
        />
      </div>
    </div>
  );
}
