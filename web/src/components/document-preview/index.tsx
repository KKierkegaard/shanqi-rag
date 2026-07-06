import { memo } from 'react';

import { ExcelCsvPreviewer } from './excel-preview';
import { ImagePreviewer } from './image-preview';
import PdfPreviewer, { IProps } from './pdf-preview';
import api, { api_host } from '@/utils/api';
import { Md } from './md';
import { TxtPreviewer } from './txt-preview';
import CsvPreview from './csv-preview';
import { DocPreviewer } from './doc-preview';
import { PptPreviewer } from './ppt-preview';

type PreviewProps = {
  fileType: string;
  className?: string;
  url: string;
  docId?: string;
};

const Preview = ({
  fileType,
  className,
  highlights,
  setWidthAndHeight,
  url,
  docId,
}: PreviewProps & Partial<IProps>) => {
  const normalizedFileType = fileType?.toLowerCase() || '';
  const isImageType =
    ['jpg', 'png', 'jpeg', 'bmp', 'tif', 'tiff', 'webp', 'gif'].indexOf(
      normalizedFileType,
    ) > -1;
  const isExcelType = ['xlsx', 'xls'].indexOf(normalizedFileType) > -1;
  const isCsvType = normalizedFileType === 'csv';
  const isMdType = normalizedFileType === 'md';
  const isTxtType = normalizedFileType === 'txt';
  const isDocxType = normalizedFileType === 'docx';
  const isDocType = normalizedFileType === 'doc';
  const isPptType = ['ppt', 'pptx'].includes(normalizedFileType);

  // Binary file types need raw file bytes from /document/get/.
  const binaryFetchUrl =
    docId && (isImageType || isExcelType || isCsvType)
      ? `${api_host}/document/get/${docId}`
      : url;
  const textFetchUrl =
    docId && (isMdType || isTxtType)
      ? `${api_host}/document/get/${docId}`
      : url;

  // PDF preview API only works for PDF; docx/pptx are converted server-side.
  const pdfUrl =
    !isImageType && !isExcelType && !isCsvType && docId
      ? api.get_document_preview(docId)
      : url;

  return (
    <>
      {isImageType && (
        <section>
          <ImagePreviewer className={className} url={binaryFetchUrl} />
        </section>
      )}

      {isExcelType && (
        <section>
          {docId ? (
            <PdfPreviewer
              highlights={highlights ?? []}
              setWidthAndHeight={setWidthAndHeight}
              url={api.get_document_preview_spreadsheet(docId)}
            />
          ) : (
            <ExcelCsvPreviewer
              className={className}
              url={binaryFetchUrl}
            />
          )}
        </section>
      )}

      {isCsvType && (
        <section>
          <CsvPreview className={className} url={binaryFetchUrl} />
        </section>
      )}

      {isMdType && (
        <section>
          <Md url={textFetchUrl} className={className} />
        </section>
      )}

      {isTxtType && (
        <section>
          <TxtPreviewer className={className} url={textFetchUrl} />
        </section>
      )}

      {isDocxType && (
        <section>
          <DocPreviewer
            className={className}
            url={url}
            docId={docId}
            highlights={highlights ?? []}
            setWidthAndHeight={setWidthAndHeight}
          />
        </section>
      )}

      {isDocType && (
        <section>
          <PdfPreviewer
            highlights={highlights ?? []}
            setWidthAndHeight={setWidthAndHeight}
            url={docId ? api.get_document_preview(docId) : url}
          />
        </section>
      )}

      {isPptType && (
        <section>
          {docId ? (
            <PdfPreviewer
              highlights={highlights ?? []}
              setWidthAndHeight={setWidthAndHeight}
              url={api.get_document_preview(docId)}
            />
          ) : (
            <PptPreviewer className={className} url={binaryFetchUrl} />
          )}
        </section>
      )}

      {!isImageType && !isExcelType && !isCsvType && !isMdType && !isTxtType && !isDocxType && !isDocType && !isPptType && (
        <section>
          <PdfPreviewer
            highlights={highlights ?? []}
            setWidthAndHeight={setWidthAndHeight}
            url={pdfUrl}
          />
        </section>
      )}
    </>
  );
};
export default memo(Preview);
