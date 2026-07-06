import { Authorization } from '@/constants/authorization';
import { getAuthorization } from '@/utils/authorization-util';
import api from '@/utils/api';
import { Spin } from '@/components/ui/spin';
import classNames from 'classnames';
import { useCallback, useEffect, useState } from 'react';
import request from '@/utils/request';

interface ImageOcrPreviewProps {
  className?: string;
  docId: string;
  imageUrl: string;
}

export const ImageOcrPreview: React.FC<ImageOcrPreviewProps> = ({
  className,
  docId,
  imageUrl,
}) => {
  const [ocrHtml, setOcrHtml] = useState<string>('');
  const [ocrLoading, setOcrLoading] = useState(false);
  const [ocrError, setOcrError] = useState('');
  const [imageSrc, setImageSrc] = useState<string | null>(null);
  const [imageLoading, setImageLoading] = useState(true);
  const [imageError, setImageError] = useState('');

  const fetchOcr = useCallback(async () => {
    if (!docId) return;
    setOcrLoading(true);
    setOcrError('');
    try {
      const url = api.get_document_preview_image(docId);
      const res = await fetch(url, {
        headers: { [Authorization]: getAuthorization() },
      });
      if (!res.ok) {
        const text = await res.text().catch(() => '');
        try {
          const json = JSON.parse(text);
          setOcrError(json.message || 'HTTP ' + res.status);
        } catch {
          setOcrError('HTTP ' + res.status);
        }
        return;
      }
      const html = await res.text();
      setOcrHtml(html);
    } catch (err) {
      setOcrError(String(err));
    } finally {
      setOcrLoading(false);
    }
  }, [docId]);

  useEffect(() => {
    fetchOcr();
  }, [fetchOcr]);

  useEffect(() => {
    if (!imageUrl) {
      setImageLoading(false);
      return;
    }
    let cancelled = false;
    let objectUrl: string | null = null;
    setImageLoading(true);
    setImageError('');
    setImageSrc((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });

    (async () => {
      try {
        const res = await request(imageUrl, {
          method: 'GET',
          responseType: 'blob',
          headers: { [Authorization]: getAuthorization() },
        });
        objectUrl = URL.createObjectURL(res.data);
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        setImageSrc(objectUrl);
      } catch {
        if (!cancelled) setImageError('图片加载失败');
      } finally {
        if (!cancelled) setImageLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [imageUrl]);

  return (
    <div
      className={classNames(
        'relative w-full h-full flex flex-col gap-2 p-4 bg-background-paper border border-border-normal rounded-md',
        className,
      )}
    >
      <div className="flex-shrink-0">
        <div className="text-xs text-text-tertiary mb-1">原始图片</div>
        <div className="border border-border-normal rounded overflow-hidden max-h-[300px] overflow-y-auto">
          {imageLoading && (
            <div className="flex items-center justify-center h-32">
              <Spin />
            </div>
          )}
          {imageError && (
            <div className="text-state-error text-xs p-2">{imageError}</div>
          )}
          {!imageLoading && imageSrc && (
            <img
              src={imageSrc}
              alt="original"
              className="w-full h-auto"
            />
          )}
        </div>
      </div>
      <div className="flex-1 overflow-auto">
        <div className="text-xs text-text-tertiary mb-1">
          MinerU OCR 解析结果
          {ocrLoading && <Spin size="small" className="ml-2" />}
        </div>
        <div
          className="border border-border-normal rounded p-2 min-h-[100px]"
          style={{ fontSize: 13, lineHeight: 1.6 }}
        >
          {ocrError ? (
            <div className="text-state-error text-xs">{ocrError}</div>
          ) : ocrLoading ? null : ocrHtml ? (
            <div dangerouslySetInnerHTML={{ __html: ocrHtml }} />
          ) : (
            <div className="text-text-tertiary text-xs">无解析结果</div>
          )}
        </div>
      </div>
    </div>
  );
};
