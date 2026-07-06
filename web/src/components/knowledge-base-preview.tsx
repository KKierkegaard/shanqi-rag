import { Button } from '@/components/ui/button';
import { RunningStatus, RunningStatusMap } from '@/constants/knowledge';
import { IDocumentInfo } from '@/interfaces/database/document';
import { IKnowledge } from '@/interfaces/database/knowledge';
import { listDocument } from '@/services/knowledge-service';
import { formatBytes } from '@/utils/file-util';
import { useQueries } from '@tanstack/react-query';
import { Eye, FileText } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

const PREVIEW_PAGE_SIZE = 20;

interface KnowledgeBasePreviewProps {
  knowledgeList: IKnowledge[];
  selectedKbIds: string[];
}

const getDocumentType = (document: IDocumentInfo) =>
  document.suffix || document.type || document.source_type || '-';

const getRunningStatusLabel = (run: IDocumentInfo['run']) =>
  RunningStatusMap[run as RunningStatus] || run;

export function KnowledgeBasePreview({
  knowledgeList,
  selectedKbIds,
}: KnowledgeBasePreviewProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);

  const selectedKnowledgeBases = useMemo(
    () => knowledgeList.filter((kb) => selectedKbIds.includes(kb.id)),
    [knowledgeList, selectedKbIds],
  );

  const documentQueries = useQueries({
    queries: selectedKnowledgeBases.map((kb) => ({
      queryKey: ['knowledgeBaseDocumentPreview', kb.id],
      enabled: open && selectedKnowledgeBases.length > 0,
      queryFn: async () => {
        const ret = await listDocument({
          kb_id: kb.id,
          page: 1,
          page_size: PREVIEW_PAGE_SIZE,
        });

        if (ret.data.code === 0) {
          return ret.data.data as { docs: IDocumentInfo[]; total: number };
        }

        return { docs: [], total: 0 };
      },
    })),
  });

  const selectedCount = selectedKnowledgeBases.length;

  return (
    <div className="relative">
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={selectedCount === 0}
        onClick={() => setOpen((value) => !value)}
        className="h-8 shrink-0 rounded-full border-[#cfe0e8] bg-white px-3 text-[#526d7a] shadow-sm hover:bg-[#f4fafc]"
        title={t('common.preview')}
      >
        <Eye className="mr-1 size-4" />
        {t('common.preview')}
      </Button>
      {open && (
        <div className="absolute left-0 top-10 z-50 w-[min(760px,calc(100vw-48px))] rounded-md border border-[#dce8ef] bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-[#e7eef3] px-4 py-3">
            <div className="min-w-0">
              <div className="text-sm font-semibold text-[#284655]">
                {t('chat.knowledgeBases')}
              </div>
              <div className="text-xs text-[#6b7f89]">
                {selectedCount} {t('common.selected')}
              </div>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setOpen(false)}
              className="h-7 px-2 text-[#526d7a]"
            >
              {t('common.close')}
            </Button>
          </div>
          <div className="max-h-[480px] overflow-auto p-3">
            {selectedKnowledgeBases.map((kb, index) => {
              const query = documentQueries[index];
              const documents = query.data?.docs ?? [];
              const total = query.data?.total ?? kb.doc_num ?? 0;

              return (
                <section
                  key={kb.id}
                  className="mb-3 rounded-md border border-[#e4edf2] bg-[#fbfdfe] last:mb-0"
                >
                  <div className="flex items-center justify-between gap-3 border-b border-[#e7eef3] px-3 py-2">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-[#284655]">
                        {kb.name}
                      </div>
                      <div className="text-xs text-[#6b7f89]">
                        {kb.doc_num || 0} {t('common.docs')} ·{' '}
                        {kb.chunk_num || 0} {t('common.chunks')}
                      </div>
                    </div>
                    {total > PREVIEW_PAGE_SIZE && (
                      <span className="shrink-0 text-xs text-[#6b7f89]">
                        {t('common.showing')} {PREVIEW_PAGE_SIZE}/{total}
                      </span>
                    )}
                  </div>
                  <div className="divide-y divide-[#edf3f6]">
                    {query.isFetching ? (
                      <div className="px-3 py-4 text-sm text-[#6b7f89]">
                        {t('common.loading')}...
                      </div>
                    ) : documents.length === 0 ? (
                      <div className="px-3 py-4 text-sm text-[#6b7f89]">
                        {t('common.noData')}
                      </div>
                    ) : (
                      documents.map((document) => (
                        <div
                          key={document.id}
                          className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 px-3 py-2"
                        >
                          <div className="flex min-w-0 items-start gap-2">
                            <FileText className="mt-0.5 size-4 shrink-0 text-[#6b8794]" />
                            <div className="min-w-0">
                              <div className="truncate text-sm text-[#284655]">
                                {document.name}
                              </div>
                              <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#6b7f89]">
                                <span>{getDocumentType(document)}</span>
                                <span>{formatBytes(document.size || 0)}</span>
                                <span>{document.update_date}</span>
                              </div>
                            </div>
                          </div>
                          <div className="flex shrink-0 flex-wrap justify-end gap-2 text-xs text-[#526d7a]">
                            <span className="rounded-md border border-[#dce8ef] bg-white px-2 py-0.5">
                              {getRunningStatusLabel(document.run)}
                            </span>
                            <span className="rounded-md border border-[#dce8ef] bg-white px-2 py-0.5">
                              {document.chunk_num || 0} {t('common.chunks')}
                            </span>
                            <span className="rounded-md border border-[#dce8ef] bg-white px-2 py-0.5">
                              {document.token_num || 0} {t('common.tokens')}
                            </span>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </section>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
