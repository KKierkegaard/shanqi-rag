import { getAuthorization } from '@/utils/authorization-util';

const baseUrl = `/v1/doc_gen`;

const getHeaders = () => ({
  'Authorization': getAuthorization(),
  'Content-Type': 'application/json',
});

const getFormHeaders = () => ({
  Authorization: getAuthorization(),
});

const getDownloadHeaders = () => ({
  Authorization: getAuthorization(),
});

const getAuthQuery = () => {
  const authorization = getAuthorization();
  return authorization.replace(/^Bearer\s+/i, '');
};

const parseDownloadFilename = (contentDisposition: string | null) => {
  if (!contentDisposition) {
    return 'document';
  }

  const utf8Match = contentDisposition.match(/filename\*\s*=\s*UTF-8''([^;\n]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch (error) {
      console.warn('Failed to decode RFC5987 filename:', error);
    }
  }

  const filenameMatch = contentDisposition.match(/filename\s*=\s*((['"]).*?\2|[^;\n]+)/i);
  if (filenameMatch?.[1]) {
    return filenameMatch[1].replace(/['"]/g, '');
  }

  return 'document';
};

export const DocumentService = {
  /**
   * 获取支持的文档类型列表
   */
  async getDocTypes() {
    const response = await fetch(`${baseUrl}/types`, {
      method: 'GET',
      headers: getHeaders(),
    });
    return response.json();
  },

  /**
   * 生成文档
   */
  async generateDocument(params: {
    topic: string;
    doc_type: string;
    reference_files?: File[];
    reference_examples?: string[];
    llm_config?: {
      llm_id?: string;
    };
  }) {
    const formData = new FormData();
    formData.append('topic', params.topic);
    formData.append('doc_type', params.doc_type);
    formData.append(
      'reference_examples',
      JSON.stringify(params.reference_examples ?? []),
    );
    if (params.llm_config) {
      formData.append('llm_config', JSON.stringify(params.llm_config));
    }
    params.reference_files?.forEach((file) => {
      formData.append('reference_files', file);
    });

    const response = await fetch(`${baseUrl}/generate`, {
      method: 'POST',
      headers: getFormHeaders(),
      body: formData,
    });
    return response.json();
  },

  /**
   * 获取任务状态
   */
  async getTaskStatus(taskId: string) {
    const response = await fetch(`${baseUrl}/task/${taskId}`, {
      method: 'GET',
      headers: getHeaders(),
    });
    return response.json();
  },

  /**
   * 获取任务列表
   */
  async listTasks() {
    const response = await fetch(`${baseUrl}/tasks`, {
      method: 'GET',
      headers: getHeaders(),
    });
    return response.json();
  },

  /**
   * 预览文档内容
   */
  async previewDocument(taskId: string) {
    const response = await fetch(`${baseUrl}/preview/${taskId}`, {
      method: 'GET',
      headers: getHeaders(),
    });
    return response.json();
  },

  /**
   * 获取文档预览 PDF Blob URL
   */
  async previewDocumentFile(taskId: string) {
    const response = await fetch(`${baseUrl}/preview_file/${taskId}`, {
      method: 'GET',
      headers: getDownloadHeaders(),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    const contentType = response.headers.get('Content-Type') || '';
    if (contentType.includes('application/json')) {
      const payload = await response.json();
      throw new Error(payload?.message || '预览失败');
    }

    const blob = await response.blob();
    if (blob.size === 0) {
      throw new Error('预览文件为空');
    }

    return window.URL.createObjectURL(blob);
  },

  /**
   * 下载文档（通过 task_id）
   */
  async downloadDocument(taskId: string) {
    try {
      const response = await fetch(`${baseUrl}/download/${taskId}`, {
        method: 'GET',
        headers: getDownloadHeaders(),
      });

      if (!response.ok) {
        const errorText = await response.text();
        console.error('Download failed with status:', response.status, errorText);
        throw new Error(errorText || `HTTP ${response.status}`);
      }

      const contentType = response.headers.get('Content-Type') || '';
      if (contentType.includes('application/json')) {
        const payload = await response.json();
        throw new Error(payload?.message || '下载失败');
      }

      // 从 Content-Disposition 获取文件名
      const contentDisposition = response.headers.get('Content-Disposition');
      const filename = parseDownloadFilename(contentDisposition);

      const blob = await response.blob();
      console.log('Download blob:', blob.size, 'bytes, type:', blob.type);
      
      if (blob.size === 0) {
        throw new Error('下载文件为空');
      }

      // 创建下载链接
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Failed to download document:', error);
      throw error;
    }
  },

  /**
   * 删除任务
   */
  async deleteTask(taskId: string) {
    const response = await fetch(`${baseUrl}/delete/${taskId}`, {
      method: 'DELETE',
      headers: getHeaders(),
    });
    return response.json();
  },

  /**
   * 创建 SSE 日志流连接
   * @param taskId 任务ID
   * @param onMessage 消息回调
   * @param onError 错误回调
   * @returns EventSource 实例，需要手动关闭
   */
  createLogStream(
    taskId: string,
    options: {
      offset?: number;
    } = {},
    onMessage: (data: {
      type: 'connected' | 'log' | 'progress' | 'status' | 'done' | 'error';
      content?: string;
      progress?: number;
      step?: string;
      status?: string;
      message?: string;
      position?: number;
    }) => void,
    onError?: (error: Event) => void
  ): EventSource {
    const auth = getAuthQuery();
    const params = new URLSearchParams();
    if (auth) {
      params.set('auth', auth);
    }
    if (typeof options.offset === 'number' && options.offset > 0) {
      params.set('offset', String(options.offset));
    }
    const query = params.toString() ? `?${params.toString()}` : '';
    const url = `${baseUrl}/logs/${taskId}${query}`;
    const eventSource = new EventSource(url);

    eventSource.onopen = () => {
      console.log('SSE connection opened');
    };

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        onMessage(data);
      } catch (error) {
        console.error('Failed to parse SSE message:', error);
      }
    };

    eventSource.onerror = (error) => {
      console.error('SSE error:', error);
      if (onError) {
        onError(error);
      }
    };

    return eventSource;
  },

  /**
   * 获取日志流 URL（用于手动 EventSource）
   */
  getLogStreamUrl(taskId: string): string {
    return `${baseUrl}/logs/${taskId}`;
  },
};
