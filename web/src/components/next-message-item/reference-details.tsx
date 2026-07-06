import ChunkMarkdownContent from '@/components/chunk-markdown-content';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import {
  Docagg,
  IReference,
  IReferenceChunk,
  IReferenceObject,
} from '@/interfaces/database/chat';
import { ChevronDown, ChevronUp, ExternalLink } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import FileIcon from '../file-icon';
import { ImageWithPopover } from '../image';
import { Button } from '../ui/button';

const formatScore = (score?: number) => {
  if (typeof score !== 'number' || Number.isNaN(score)) {
    return '--';
  }
  return score.toFixed(4);
};

interface ReferenceDetailsProps {
  reference?: IReference | IReferenceObject;
  clickDocumentButton?: (documentId: string, chunk: IReferenceChunk) => void;
}

export function ReferenceDetails({
  reference,
  clickDocumentButton,
}: ReferenceDetailsProps) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  const chunks = useMemo(() => {
    if (!reference?.chunks) return [];
    return Array.isArray(reference.chunks)
      ? reference.chunks
      : Object.values(reference.chunks);
  }, [reference?.chunks]);

  const docAggs = useMemo(() => {
    if (!reference?.doc_aggs) return {};
    const docList = Array.isArray(reference.doc_aggs)
      ? reference.doc_aggs
      : Object.values(reference.doc_aggs);

    return docList.reduce<Record<string, Docagg>>((acc, doc) => {
      if (doc?.doc_id) {
        acc[doc.doc_id] = doc;
      }
      return acc;
    }, {});
  }, [reference?.doc_aggs]);

  const handleViewDocument = (chunk: IReferenceChunk) => {
    const docId = chunk.document_id;
    if (docId && clickDocumentButton) {
      clickDocumentButton(docId, chunk);
    }
  };

  if (chunks.length === 0) {
    return null;
  }

  return (
    <div className="mt-4 border-t border-border pt-4">
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-medium text-text-primary">
          {t('chat.reference')} ({chunks.length})
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setExpanded(!expanded)}
          className="h-auto p-1"
        >
          {expanded ? (
            <>
              <ChevronUp className="h-4 w-4 mr-1" />
              {t('chat.collapse')}
            </>
          ) : (
            <>
              <ChevronDown className="h-4 w-4 mr-1" />
              {t('chat.expand')}
            </>
          )}
        </Button>
      </div>

      {expanded && (
        <div className="space-y-3 max-h-96 overflow-y-auto">
          {chunks.map((chunk, index) => {
            const docInfo = docAggs[chunk.document_id];
            const documentName =
              chunk.document_name || docInfo?.doc_name || 'Unknown Document';
            const canPreview = Boolean(
              chunk.document_id && clickDocumentButton,
            );
            return (
              <Card key={chunk.id || index} className="bg-bg-hover">
                <CardHeader className="p-3 pb-2">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="text-xs font-medium text-text-quaternary bg-bg-border px-1.5 py-0.5 rounded">
                          [{index + 1}]
                        </span>
                        {chunk.similarity !== undefined && (
                          <span className="text-xs text-text-tertiary">
                            {Math.round(chunk.similarity * 100)}%
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-text-tertiary">
                        <span>bm25: {formatScore(chunk.term_similarity)}</span>
                        <span>
                          vector: {formatScore(chunk.vector_similarity)}
                        </span>
                        <span>final: {formatScore(chunk.similarity)}</span>
                      </div>
                      <div className="flex items-center gap-2 min-w-0">
                        <FileIcon id={chunk.document_id} name={documentName} />
                        <div className="min-w-0">
                          <div className="text-xs text-text-tertiary">
                            {t('chunk.originalReference')}
                          </div>
                          <div className="text-sm font-medium text-text-primary truncate">
                            {documentName}
                          </div>
                        </div>
                      </div>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleViewDocument(chunk)}
                      className="h-8 px-2 text-xs shrink-0"
                      title={t('chat.viewOriginal')}
                      disabled={!canPreview}
                    >
                      <ExternalLink className="h-3.5 w-3.5 mr-1" />
                      {t('chat.viewOriginal')}
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="p-3 pt-0">
                  <div className="mb-2 text-xs text-text-tertiary">
                    {t('chunk.chunkResult')}
                  </div>
                  <div className="text-sm text-text-secondary bg-bg-base p-3 rounded border border-border overflow-x-auto">
                    {chunk.image_id && (
                      <ImageWithPopover
                        id={chunk.image_id}
                      />
                    )}
                    <ChunkMarkdownContent>
                      {chunk.content || t('chat.noContent')}
                    </ChunkMarkdownContent>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {!expanded && (
        <div className="text-xs text-text-tertiary">
          {t('chat.clickToExpandReference')}
        </div>
      )}
    </div>
  );
}
