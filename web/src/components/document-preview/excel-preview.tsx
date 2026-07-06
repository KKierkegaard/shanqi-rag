// import { useFetchExcel } from '@/pages/document-viewer/hooks';
import { Authorization } from '@/constants/authorization';
import { Spin } from '@/components/ui/spin';
import api from '@/utils/api';
import { getAuthorization } from '@/utils/authorization-util';
import classNames from 'classnames';
import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useFetchExcel } from './hooks';

interface ExcelCsvPreviewerProps {
  className?: string;
  url: string;
  /** When set (knowledge-base document), preview via server MD — supports .xls and .xlsx; browser-only preview is xlsx-only. */
  docId?: string;
}

/** Server-side openpyxl/xlrd → Markdown (same family as ingestion). */
const ExcelServerSpreadsheetPreview: React.FC<{
  className?: string;
  docId: string;
}> = ({ className, docId }) => {
  const [md, setMd] = useState('');
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!docId) return;
    let cancelled = false;
    setLoading(true);
    setErr('');
    setMd('');

    fetch(api.get_document_preview_spreadsheet(docId), {
      headers: { [Authorization]: getAuthorization() },
    })
      .then(async (res) => {
        const text = await res.text();
        if (!res.ok) {
          let msg = `HTTP ${res.status}`;
          try {
            const j = JSON.parse(text);
            if (j.message) msg = j.message;
          } catch {
            if (text) msg = text.slice(0, 300);
          }
          throw new Error(msg);
        }
        return text;
      })
      .then((t) => {
        if (!cancelled) setMd(t);
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [docId]);

  return (
    <div
      className={classNames(
        'relative w-full min-h-[220px] p-4 bg-background-paper border border-border-normal rounded-md excel-csv-previewer',
        className,
      )}
    >
      {loading && (
        <div className="flex items-center justify-center min-h-[200px]">
          <Spin />
        </div>
      )}
      {err && (
        <div className="text-state-error text-sm whitespace-pre-wrap">{err}</div>
      )}
      {!loading && !err && (
        <div
          className="markdown-body overflow-auto max-h-[min(480px,70vh)] text-sm prose prose-sm dark:prose-invert max-w-none"
          style={{ fontSize: 13 }}
        >
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{md}</ReactMarkdown>
        </div>
      )}
    </div>
  );
};

/** Browser @js-preview/excel (xlsx zip only; legacy .xls fails with JSZip). */
const ExcelJsPreview: React.FC<{
  className?: string;
  url: string;
}> = ({ className, url }) => {
  const { containerRef, error } = useFetchExcel(url);

  return (
    <div
      className={classNames(
        'relative w-full min-h-[220px] p-4 bg-background-paper border border-border-normal rounded-md excel-csv-previewer',
        className,
      )}
    >
      <div ref={containerRef} className="min-h-[200px] w-full" />
      {error ? (
        <div className="mt-2 text-state-error text-sm whitespace-pre-wrap">
          {error}
        </div>
      ) : null}
    </div>
  );
};

export const ExcelCsvPreviewer: React.FC<ExcelCsvPreviewerProps> = ({
  className,
  url,
  docId,
}) => {
  if (docId) {
    return <ExcelServerSpreadsheetPreview docId={docId} className={className} />;
  }
  return <ExcelJsPreview url={url} className={className} />;
};
