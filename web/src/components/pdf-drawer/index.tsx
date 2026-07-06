import DocumentPreview from '@/components/document-preview';
import FileIcon from '@/components/file-icon';
import { IModalProps } from '@/interfaces/common';
import { IReferenceChunk } from '@/interfaces/database/chat';
import { IChunk } from '@/interfaces/database/knowledge';
import { useGetChunkHighlights, useGetDocumentUrl } from '@/hooks/document-hooks';
import { getExtension, getKnowledgeFilePreviewType } from '@/utils/document-util';
import { Drawer } from 'antd';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

interface IProps extends IModalProps<any> {
  documentId: string;
  chunk: IChunk | IReferenceChunk;
  width?: string | number;
  height?: string | number;
}

export const PdfDrawer = ({
  visible = false,
  hideModal,
  documentId,
  chunk,
  width = '50vw',
  height,
}: IProps) => {
  const { t } = useTranslation();
  const getDocumentUrl = useGetDocumentUrl(documentId);
  const { highlights, setWidthAndHeight } = useGetChunkHighlights(chunk);

  const documentName = useMemo(() => {
    return (
      (chunk as IChunk)?.doc_name ||
      (chunk as IReferenceChunk)?.document_name ||
      ''
    );
  }, [chunk]);

  const fileType = useMemo(() => {
    if (!documentName) return '';
    const ext = getExtension(documentName);
    return getKnowledgeFilePreviewType({
      type: (chunk as IReferenceChunk)?.doc_type || ext,
      name: documentName,
    });
  }, [chunk, documentName]);

  const url = getDocumentUrl();

  return (
    <Drawer
      title={
        <div className="flex min-w-0 items-center gap-2">
          {documentId && documentName ? (
            <FileIcon id={documentId} name={documentName} />
          ) : null}
          <span className="truncate">
            {documentName || t('common.documentPreviewer')}
          </span>
        </div>
      }
      onClose={hideModal}
      open={visible}
      width={width}
      height={height}
    >
      {visible && documentId ? (
        <div className="h-[calc(100dvh-140px)] overflow-auto">
          <DocumentPreview
            className="h-full"
            fileType={fileType || 'pdf'}
            docId={documentId}
            highlights={highlights}
            setWidthAndHeight={setWidthAndHeight}
            url={url}
          />
        </div>
      ) : null}
    </Drawer>
  );
};

export default PdfDrawer;
