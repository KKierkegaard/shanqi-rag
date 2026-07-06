import { Authorization } from '@/constants/authorization';
import { useGetKnowledgeSearchParams } from '@/hooks/route-hook';
import { useGetPipelineResultSearchParams } from '@/pages/dataflow-result/hooks';
import api, { api_host } from '@/utils/api';
import { getAuthorization } from '@/utils/authorization-util';
import jsPreviewExcel from '@js-preview/excel';
import '@js-preview/excel/lib/index.css';
import { useSize } from 'ahooks';
import axios from 'axios';
import mammoth from 'mammoth';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

export const useDocumentResizeObserver = () => {
  const [containerWidth, setContainerWidth] = useState<number>();
  const [containerRef, setContainerRef] = useState<HTMLElement | null>(null);
  const size = useSize(containerRef);

  const onResize = useCallback((width?: number) => {
    if (width) {
      setContainerWidth(width);
    }
  }, []);

  useEffect(() => {
    onResize(size?.width);
  }, [size?.width, onResize]);

  return { containerWidth, setContainerRef };
};

function highlightPattern(text: string, pattern: string, pageNumber: number) {
  if (pageNumber === 2) {
    return `<mark>${text}</mark>`;
  }
  if (text.trim() !== '' && pattern.match(text)) {
    // return pattern.replace(text, (value) => `<mark>${value}</mark>`);
    return `<mark>${text}</mark>`;
  }
  return text.replace(pattern, (value) => `<mark>${value}</mark>`);
}

export const useHighlightText = (searchText: string = '') => {
  const textRenderer = useCallback(
    (textItem: any) => {
      return highlightPattern(textItem.str, searchText, textItem.pageNumber);
    },
    [searchText],
  );

  return textRenderer;
};

export const useGetDocumentUrl = (isAgent: boolean) => {
  const { documentId } = useGetKnowledgeSearchParams();
  const { createdBy, documentId: id } = useGetPipelineResultSearchParams();

  const url = useMemo(() => {
    if (isAgent) {
      return api.downloadFile + `?id=${id}&created_by=${createdBy}`;
    }
    return `${api_host}/document/get/${documentId}`;
  }, [createdBy, documentId, id, isAgent]);

  return url;
};

export const useCatchError = (api: string) => {
  const [error, setError] = useState('');
  const fetchDocument = useCallback(async () => {
    const ret = await axios.get(api);
    const { data } = ret;
    if (!(data instanceof ArrayBuffer) && data.code !== 0) {
      setError(data.message);
    }
    return ret;
  }, [api]);

  useEffect(() => {
    fetchDocument();
  }, [fetchDocument]);

  return { fetchDocument, error };
};

export const useFetchDocument = () => {
  const fetchDocument = useCallback(async (api: string) => {
    const ret = await axios.get(api, {
      headers: {
        [Authorization]: getAuthorization(),
      },
      responseType: 'arraybuffer',
    });
    return ret;
  }, []);

  return { fetchDocument };
};

export const useFetchExcel = (filePath: string) => {
  const [status, setStatus] = useState(true);
  const [error, setError] = useState('');
  const { fetchDocument } = useFetchDocument();
  const containerRef = useRef<HTMLDivElement>(null);
  const previewerRef = useRef<ReturnType<typeof jsPreviewExcel.init> | null>(null);

  useEffect(() => {
    if (!filePath) return;

    let cancelled = false;
    setError('');
    setStatus(true);

    previewerRef.current?.destroy();
    previewerRef.current = null;

    const waitForContainer = async (maxMs: number) => {
      const step = 50;
      let waited = 0;
      while (!cancelled && waited < maxMs) {
        if (containerRef.current) return true;
        await new Promise((r) => setTimeout(r, step));
        waited += step;
      }
      return Boolean(containerRef.current);
    };

    const timer = setTimeout(async () => {
      try {
        const result = await fetchDocument(filePath);
        if (cancelled) return;

        const buf = result.data as ArrayBuffer;
        if (buf && buf.byteLength < 2048) {
          const head = new TextDecoder('utf-8', { fatal: false }).decode(
            buf.slice(0, Math.min(buf.byteLength, 256)),
          );
          if (head.trimStart().startsWith('{')) {
            setStatus(false);
            setError('无法加载表格文件（接口返回了非表格数据，请检查登录是否有效）');
            return;
          }
        }

        const ready = await waitForContainer(4000);
        if (cancelled || !ready || !containerRef.current) {
          setStatus(false);
          setError('预览区域未就绪，请展开原文参考后重试');
          return;
        }

        previewerRef.current = jsPreviewExcel.init(containerRef.current);
        await previewerRef.current.preview(buf);
        if (!cancelled) {
          setStatus(true);
          setError('');
        }
      } catch (err: any) {
        if (cancelled) return;
        console.warn('Excel preview failed', err);
        previewerRef.current?.destroy();
        previewerRef.current = null;
        setStatus(false);
        setError(err?.message || '表格预览失败');
      }
    }, 50);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      previewerRef.current?.destroy();
      previewerRef.current = null;
    };
  }, [filePath, fetchDocument]);

  return { status, containerRef, error };
};

export const useFetchDocx = (filePath: string) => {
  const [succeed, setSucceed] = useState(true);
  const [error, setError] = useState<string>();
  const { fetchDocument } = useFetchDocument();
  const containerRef = useRef<HTMLDivElement>(null);

  const fetchDocumentAsync = useCallback(async () => {
    try {
      const jsonFile = await fetchDocument(filePath);
      mammoth
        .convertToHtml(
          { arrayBuffer: jsonFile.data },
          { includeDefaultStyleMap: true },
        )
        .then((result) => {
          setSucceed(true);
          const docEl = document.createElement('div');
          docEl.className = 'document-container';
          docEl.innerHTML = result.value;
          const container = containerRef.current;
          if (container) {
            container.innerHTML = docEl.outerHTML;
          }
        })
        .catch(() => {
          setSucceed(false);
        });
    } catch (error: any) {
      setError(error.toString());
    }
  }, [filePath, fetchDocument]);

  useEffect(() => {
    fetchDocumentAsync();
  }, [fetchDocumentAsync]);

  return { succeed, containerRef, error };
};
