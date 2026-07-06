import { Images, SupportedPreviewDocumentTypes } from '@/constants/common';
import { IReferenceChunk } from '@/interfaces/database/chat';
import { IChunk, IKnowledgeFile } from '@/interfaces/database/knowledge';
import { UploadFile } from 'antd';
import { get } from 'lodash';
import { v4 as uuid } from 'uuid';

export const buildChunkHighlights = (
  selectedChunk: IChunk | IReferenceChunk,
  size: { width: number; height: number },
) => {
  return Array.isArray(selectedChunk?.positions) &&
    selectedChunk.positions.every((x) => Array.isArray(x))
    ? selectedChunk?.positions?.map((x) => {
        const boundingRect = {
          width: size.width,
          height: size.height,
          x1: x[1],
          x2: x[2],
          y1: x[3],
          y2: x[4],
        };
        return {
          id: uuid(),
          comment: {
            text: '',
            emoji: '',
          },
          content: {
            text:
              get(selectedChunk, 'content_with_weight') ||
              get(selectedChunk, 'content', ''),
          },
          position: {
            boundingRect: boundingRect,
            rects: [boundingRect],
            pageNumber: x[0],
          },
        };
      })
    : [];
};

export const isFileUploadDone = (file: UploadFile) => file.status === 'done';

export const getExtension = (name: string) =>
  name?.slice(name.lastIndexOf('.') + 1).toLowerCase() ?? '';

export const isPdf = (name: string) => {
  return getExtension(name) === 'pdf';
};

export const getUnSupportedFilesCount = (message: string) => {
  return message.split('\n').length;
};

export const isSupportedPreviewDocumentType = (fileExtension: string) => {
  return SupportedPreviewDocumentTypes.includes(fileExtension);
};

export const isImage = (image: string) => {
  return [...Images, 'svg'].some((x) => x === image);
};

/** Map knowledge file metadata to DocumentPreview fileType (must match document-preview/index). */
export const getKnowledgeFilePreviewType = (
  doc?: Pick<IKnowledgeFile, 'type' | 'name'>,
): string => {
  if (!doc?.name) return 'unknown';
  const ext = getExtension(doc.name);
  switch (doc.type) {
    case 'pdf':
      return 'pdf';
    // 后端 filename_type 将 doc/docx/ppt/pptx/xls/xlsx/txt/md 等均标为 FileType.DOC（'doc'），
    // 必须按扩展名区分预览分支，否则会误判为 PdfPreviewer 并触发无鉴权请求 → 401。
    case 'doc':
    case 'docx': {
      if (['xlsx', 'xls'].includes(ext)) return 'xlsx';
      if (ext === 'csv') return 'csv';
      if (ext === 'md') return 'md';
      if (ext === 'txt') return 'txt';
      if (['pptx', 'ppt'].includes(ext)) return 'pptx';
      if (ext === 'docx') return 'docx';
      return ext || 'doc';
    }
    case 'visual':
      return Images.some((x) => x === ext) ? ext : 'visual';
    case 'txt':
    case 'md':
      return doc.type;
    default:
      break;
  }
  if (['pptx', 'ppt'].includes(ext)) return 'pptx';
  if (['xlsx', 'xls'].includes(ext)) return 'xlsx';
  if (ext === 'csv') return 'csv';
  if ([...Images, 'gif', 'webp'].includes(ext)) return ext;
  return ext || 'unknown';
};
