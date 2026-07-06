import message from '@/components/ui/message';
import { Spin } from '@/components/ui/spin';
import { Authorization } from '@/constants/authorization';
import api from '@/utils/api';
import { getAuthorization } from '@/utils/authorization-util';
import request from '@/utils/request';
import classNames from 'classnames';
import { useCallback, useEffect, useState } from 'react';
import PdfPreviewer from './pdf-preview';
interface DocPreviewerProps {
  className?: string;
  url: string;
  docId?: string;
  highlights?: any[];
  setWidthAndHeight?: (width: number, height: number) => void;
}

export const DocPreviewer: React.FC<DocPreviewerProps> = ({
  className,
  url,
  docId,
  highlights,
  setWidthAndHeight,
}) => {
  const [htmlContent, setHtmlContent] = useState<string>('');
  const [loading, setLoading] = useState(false);

  // Fallback: browser-side mammoth conversion for raw docx URL (e.g. upload preview).
  const fetchDocument = useCallback(async () => {
    if (!url || docId) return;

    setLoading(true);
    const res = await request(url, {
      method: 'GET',
      responseType: 'blob',
      headers: { [Authorization]: getAuthorization() },
      onError: () => {
        message.error('文档解析失败');
        console.error('Error loading document:', url);
      },
    });
    try {
      const mammothModule = await import('mammoth');
      const arrayBuffer = await res.data.arrayBuffer();
      const result = await mammothModule.default.convertToHtml(
        { arrayBuffer },
        { includeDefaultStyleMap: true },
      );
      const styledContent = result.value
        .replace(/<p>/g, '<p class="mb-2">')
        .replace(/<h(\d)>/g, '<h$1 class="font-semibold mt-4 mb-2">');
      setHtmlContent(styledContent);
    } catch (err) {
      message.error('文档解析失败');
      console.error('Error parsing document:', err);
    }
    setLoading(false);
  }, [docId, url]);

  useEffect(() => {
    fetchDocument();
  }, [fetchDocument]);

  // When docId is available, backend returns PDF (via Gotenberg) - render with PdfPreviewer.
  if (docId) {
    return (
      <PdfPreviewer
        highlights={highlights ?? []}
        setWidthAndHeight={setWidthAndHeight}
        url={api.get_document_preview(docId)}
        className={className}
      />
    );
  }

  return (
    <div
      className={classNames(
        'relative w-full h-full p-4 bg-background-paper border border-border-normal rounded-md',
        className,
      )}
    >
      {loading && (
        <div className="absolute inset-0 flex items-center justify-center">
          <Spin />
        </div>
      )}
      {!loading && <div dangerouslySetInnerHTML={{ __html: htmlContent }} />}
    </div>
  );
};
