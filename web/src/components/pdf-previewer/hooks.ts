import { Authorization } from '@/constants/authorization';
import { getAuthorization } from '@/utils/authorization-util';
import axios from 'axios';
import { useCallback, useEffect, useState } from 'react';

export const useCatchDocumentError = (url: string) => {
  const [error, setError] = useState<string>('');

  const fetchDocument = useCallback(async () => {
    if (!url) return;
    try {
      const { data, status } = await axios.get(url, {
        headers: { [Authorization]: getAuthorization() },
        validateStatus: () => true,
      });
      if (status === 401 || status === 403) {
        setError(
          status === 401 ? '401: Unauthorized' : '403: Forbidden',
        );
        return;
      }
      if (
        data &&
        typeof data === 'object' &&
        !Array.isArray(data) &&
        'code' in data &&
        (data as { code: number }).code !== 0
      ) {
        setError(String((data as { message?: string }).message ?? ''));
      } else {
        setError('');
      }
    } catch {
      setError('');
    }
  }, [url]);
  useEffect(() => {
    fetchDocument();
  }, [fetchDocument]);

  return error;
};
