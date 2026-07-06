import { MessageType } from '@/constants/chat';
import {
  Docagg,
  IReference,
  IReferenceChunk,
  IReferenceObject,
  Message,
} from '@/interfaces/database/chat';
import { downloadFileFromBlob } from '@/utils/file-util';

function escapeHtml(value?: string) {
  return (value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function stripMarkdown(value?: string) {
  return (value || '')
    .replace(/```[\s\S]*?```/g, (match) => match.replace(/```/g, ''))
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[*_~`>#-]/g, '')
    .trim();
}

function buildSafeFilename(value?: string) {
  const name = (value || 'chat')
    .trim()
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_');
  return `${name || 'chat'}.doc`;
}

function normalizeReferenceChunks(
  reference?: IReference | IReferenceObject,
): IReferenceChunk[] {
  if (!reference?.chunks) {
    return [];
  }
  return Array.isArray(reference.chunks)
    ? reference.chunks
    : Object.values(reference.chunks);
}

function normalizeReferenceDocs(
  reference?: IReference | IReferenceObject,
): Record<string, Docagg> {
  if (!reference?.doc_aggs) {
    return {};
  }
  const docs = Array.isArray(reference.doc_aggs)
    ? reference.doc_aggs
    : Object.values(reference.doc_aggs);
  return docs.reduce<Record<string, Docagg>>((acc, doc) => {
    if (doc?.doc_id) {
      acc[doc.doc_id] = doc;
    }
    return acc;
  }, {});
}

function formatScore(score?: number) {
  if (typeof score !== 'number' || Number.isNaN(score)) {
    return '';
  }
  return `，相似度：${Math.round(score * 100)}%`;
}

function buildReferenceText(reference?: IReference | IReferenceObject) {
  const chunks = normalizeReferenceChunks(reference);
  const docs = normalizeReferenceDocs(reference);

  if (chunks.length === 0) {
    return '';
  }

  const items = chunks
    .map((chunk, index) => {
      const docName =
        chunk.document_name ||
        docs[chunk.document_id]?.doc_name ||
        'Unknown Document';
      const content = escapeHtml(stripMarkdown(chunk.content || '')).replace(
        /\n/g,
        '<br />',
      );

      return `
        <div class="reference-item">
          <p class="reference-title">
            <b>[${index + 1}] ${escapeHtml(docName)}</b>${formatScore(
              chunk.similarity,
            )}
          </p>
          <p class="reference-content">${content || '暂无分块内容。'}</p>
        </div>
      `;
    })
    .join('');

  return `
    <section class="references">
      <h3>引用来源与分块内容</h3>
      ${items}
    </section>
  `;
}

export function exportChatToWord({
  title,
  messages,
  references = [],
}: {
  title?: string;
  messages?: Message[];
  references?: Array<IReference | IReferenceObject>;
}) {
  let assistantIndex = 0;
  const rows = (messages || [])
    .filter((message) => message.content?.trim())
    .map((message) => {
      const isAssistant = message.role === MessageType.Assistant;
      const role = isAssistant ? '助手' : '用户';
      const reference = isAssistant
        ? (message as any).reference || references[assistantIndex++]
        : undefined;
      const content = escapeHtml(stripMarkdown(message.content)).replace(
        /\n/g,
        '<br />',
      );

      return `
        <section class="message">
          <h2>${role}</h2>
          <p>${content}</p>
          ${buildReferenceText(reference)}
        </section>
      `;
    })
    .join('');

  const html = `
    <html xmlns:o="urn:schemas-microsoft-com:office:office"
      xmlns:w="urn:schemas-microsoft-com:office:word"
      xmlns="http://www.w3.org/TR/REC-html40">
      <head>
        <meta charset="utf-8" />
        <title>${escapeHtml(title || 'Chat')}</title>
        <style>
          body { font-family: "Microsoft YaHei", Arial, sans-serif; line-height: 1.6; }
          h1 { font-size: 22pt; }
          h2 { font-size: 13pt; margin-bottom: 4px; }
          .meta { color: #666; font-size: 10pt; }
          .message { margin-top: 18px; padding-top: 10px; border-top: 1px solid #ddd; }
          h3 { font-size: 11pt; margin: 12px 0 6px; }
          .references { color: #444; font-size: 10pt; margin-top: 10px; }
          .reference-item { margin: 8px 0; padding: 8px; border: 1px solid #ddd; }
          .reference-title { margin: 0 0 6px; color: #333; }
          .reference-content { margin: 0; color: #555; }
        </style>
      </head>
      <body>
        <h1>${escapeHtml(title || 'Chat')}</h1>
        <p class="meta">导出时间：${escapeHtml(new Date().toLocaleString())}</p>
        ${rows || '<p>暂无对话内容。</p>'}
      </body>
    </html>
  `;

  const blob = new Blob(['\ufeff', html], {
    type: 'application/msword;charset=utf-8',
  });
  downloadFileFromBlob(blob, buildSafeFilename(title));
}
