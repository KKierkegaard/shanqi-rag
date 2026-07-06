import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Card,
  Button,
  Input,
  Select,
  Spin,
  Empty,
  Modal,
  message,
  Typography,
  Flex,
  Space,
  Divider,
  List,
  Tag,
  Progress,
  Badge,
  Upload,
} from 'antd';
import {
  FileTextOutlined,
  DownloadOutlined,
  DeleteOutlined,
  EyeOutlined,
  RocketOutlined,
  CheckCircleOutlined,
  LoadingOutlined,
  CloseCircleOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import type { UploadFile } from 'antd/es/upload/interface';
import styles from './index.less';
import { DocumentService } from './service';
import { useFetchLlmList } from './use-fetch-llm-list';
import i18n from '@/locales/config';

const { Title, Text, Paragraph } = Typography;

interface DocType {
  id: string;
  name: string;
  description: string;
  output_ext: string;
}

interface TaskItem {
  id: string;
  task_id: string;
  doc_type: string;
  topic: string;
  status: string;
  progress: number;
  current_step: string;
  output_file?: string;
  output_filename?: string;
  file_size?: number;
  created_at?: string;
  error?: string;
}

interface LogEntry {
  timestamp: string;
  type: 'info' | 'warning' | 'error' | 'progress';
  content: string;
}

interface PreviewContent {
  taskId: string;
  title: string;
  url?: string;
  content?: string;
}

const ACTIVE_TASK_STORAGE_KEY = 'doc-gen-active-task';
const REFERENCE_EXAMPLES = [
  { key: 'fuel', label: '燃油重卡示例', topic: '燃油重卡' },
  { key: 'new_energy', label: '新能源重卡示例', topic: '新能源重卡' },
];

const DocGenPage = () => {
  const [loading, setLoading] = useState(false);
  const [docTypes, setDocTypes] = useState<DocType[]>([]);
  const [topic, setTopic] = useState('');
  const [selectedDocType, setSelectedDocType] = useState<string>('');
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [generating, setGenerating] = useState(false);
  const [taskStatus, setTaskStatus] = useState<{
    task_id: string;
    status: string;
    progress: number;
    current_step: string;
  } | null>(null);
  const [logEntries, setLogEntries] = useState<LogEntry[]>([]);
  const [showLogPanel, setShowLogPanel] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewContent, setPreviewContent] = useState<PreviewContent | null>(null);
  const [previewVisible, setPreviewVisible] = useState(false);
  const { data: llmList, loading: llmLoading } = useFetchLlmList();
  const [selectedLlm, setSelectedLlm] = useState<string>('');
  const [referenceFiles, setReferenceFiles] = useState<UploadFile[]>([]);
  const [selectedReferenceExamples, setSelectedReferenceExamples] = useState<
    string[]
  >(
    [],
  );

  const pollingRef = useRef<NodeJS.Timeout | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const logPanelRef = useRef<HTMLDivElement>(null);
  const previewObjectUrlRef = useRef<string | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const reconnectAttemptRef = useRef(0);
  const lastLogPositionRef = useRef(0);
  const intentionalDisconnectRef = useRef(false);

  const persistActiveTask = useCallback((task: Partial<TaskItem> | null) => {
    if (!task?.task_id) {
      window.sessionStorage.removeItem(ACTIVE_TASK_STORAGE_KEY);
      return;
    }
    window.sessionStorage.setItem(
      ACTIVE_TASK_STORAGE_KEY,
      JSON.stringify({
        task_id: task.task_id,
        doc_type: task.doc_type || '',
        topic: task.topic || '',
        created_at: task.created_at || '',
      }),
    );
  }, []);

  const readPersistedActiveTask = useCallback((): Partial<TaskItem> | null => {
    const raw = window.sessionStorage.getItem(ACTIVE_TASK_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    try {
      const parsed = JSON.parse(raw);
      return parsed?.task_id ? parsed : null;
    } catch (error) {
      console.warn('Failed to parse persisted doc-gen task:', error);
      window.sessionStorage.removeItem(ACTIVE_TASK_STORAGE_KEY);
      return null;
    }
  }, []);

  const revokePreviewUrl = useCallback(() => {
    if (previewObjectUrlRef.current) {
      window.URL.revokeObjectURL(previewObjectUrlRef.current);
      previewObjectUrlRef.current = null;
    }
  }, []);

  const clearReconnectTimer = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
  }, []);

  const upsertTask = useCallback((task: TaskItem) => {
    setTasks((prev) => {
      const next = [...prev];
      const index = next.findIndex((item) => item.task_id === task.task_id);
      if (index >= 0) {
        next[index] = { ...next[index], ...task };
      } else {
        next.unshift(task);
      }

      return next.sort((a, b) => {
        const aTime = a.created_at ? new Date(a.created_at).getTime() : 0;
        const bTime = b.created_at ? new Date(b.created_at).getTime() : 0;
        return bTime - aTime;
      });
    });
  }, []);

  const fetchDocTypes = useCallback(async () => {
    try {
      setLoading(true);
      const res = await DocumentService.getDocTypes();
      if (res.code === 0 && res.data) {
        setDocTypes(res.data);
        if (res.data.length > 0 && !selectedDocType) {
          setSelectedDocType(res.data[0].id);
        }
      } else {
          message.error(res.message || '获取文档类型失败');
      }
    } catch (error) {
      console.error('Failed to fetch doc types:', error);
      message.error('获取文档类型失败');
    } finally {
      setLoading(false);
    }
  }, [selectedDocType]);

  const fetchTasks = useCallback(async () => {
    try {
      const res = await DocumentService.listTasks();
      if (res.code === 0 && res.data) {
        setTasks(res.data);
      }
    } catch (error) {
      console.error('Failed to fetch tasks:', error);
    }
  }, []);

  const loadPreview = useCallback(
    async (task: TaskItem, silent = false) => {
      if (task.status !== 'completed') {
        if (!silent) {
          message.warning('文档尚未生成完成');
        }
        return;
      }

      try {
        setPreviewLoading(true);
        revokePreviewUrl();

        try {
          const url = await DocumentService.previewDocumentFile(task.task_id);
          previewObjectUrlRef.current = url;
          setPreviewContent({
            taskId: task.task_id,
            title: task.output_filename || task.topic,
            url,
          });
          setPreviewVisible(true);
        } catch (filePreviewError) {
          console.warn('File preview failed, fallback to text preview:', filePreviewError);
          const res = await DocumentService.previewDocument(task.task_id);
          if (res.code === 0 && res.data) {
            setPreviewContent({
              taskId: task.task_id,
              title: res.data.filename || task.output_filename || task.topic,
              content: res.data.preview || '暂无可预览内容',
            });
            setPreviewVisible(true);
          } else {
            throw new Error(res.message || '预览失败');
          }
        }
      } catch (error) {
        console.error('Failed to preview document:', error);
        if (!silent) {
          message.error('预览失败');
        }
      } finally {
        setPreviewLoading(false);
      }
    },
    [revokePreviewUrl],
  );

  const pollTaskStatus = useCallback(
    async (taskMeta: Partial<TaskItem>) => {
      try {
        const taskId = taskMeta.task_id || '';
        if (!taskId) {
          return null;
        }
        const res = await DocumentService.getTaskStatus(taskId);
        if (res.code !== 0 || !res.data) {
          return null;
        }

        const status = res.data;
        const currentTask: TaskItem = {
          id: status.task_id,
          task_id: status.task_id,
          doc_type: taskMeta.doc_type || '',
          topic: taskMeta.topic || '',
          status: status.status,
          progress: status.progress || 0,
          current_step: status.current_step || '处理中...',
          output_file: status.output_file,
          output_filename: status.output_filename,
          file_size: status.file_size,
          created_at: taskMeta.created_at,
          error: status.error,
        };
        upsertTask(currentTask);

        setTaskStatus({
          task_id: status.task_id,
          status: status.status,
          progress: status.progress || 0,
          current_step: status.current_step || '处理中...',
        });

        if (status.status === 'completed') {
          clearReconnectTimer();
          reconnectAttemptRef.current = 0;
          if (pollingRef.current) {
            clearInterval(pollingRef.current);
            pollingRef.current = null;
          }
          intentionalDisconnectRef.current = true;
          eventSourceRef.current?.close();
          eventSourceRef.current = null;
          setGenerating(false);
          persistActiveTask(null);

          setLogEntries((prev) => [
            ...prev,
            {
              timestamp: new Date().toLocaleTimeString(),
              type: 'progress',
              content: '文档生成完成！',
            },
          ]);

          await fetchTasks();
          message.success('文档生成完成！');
        } else if (status.status === 'failed') {
          clearReconnectTimer();
          reconnectAttemptRef.current = 0;
          if (pollingRef.current) {
            clearInterval(pollingRef.current);
            pollingRef.current = null;
          }
          intentionalDisconnectRef.current = true;
          eventSourceRef.current?.close();
          eventSourceRef.current = null;
          setGenerating(false);
          persistActiveTask(null);

          setLogEntries((prev) => [
            ...prev,
            {
              timestamp: new Date().toLocaleTimeString(),
              type: 'error',
              content: '生成失败: ' + (status.error || '未知错误'),
            },
          ]);

          await fetchTasks();
          message.error(status.error || '生成失败');
        }
        return status.status || null;
      } catch (error) {
        console.error('Failed to poll task status:', error);
        return null;
      }
    },
    [clearReconnectTimer, fetchTasks, persistActiveTask, upsertTask],
  );

  const syncTaskStatusOnce = useCallback(
    async (taskMeta: Partial<TaskItem>) => {
      return pollTaskStatus(taskMeta);
    },
    [pollTaskStatus],
  );

  const startPolling = useCallback(
    (taskMeta: Partial<TaskItem>) => {
      if (pollingRef.current) {
        return;
      }
      pollingRef.current = setInterval(() => pollTaskStatus(taskMeta), 2000);
    },
    [pollTaskStatus],
  );

  const connectTaskTracking = useCallback(
    (
      taskMeta: Partial<TaskItem>,
      options: {
        appendRestoreLog?: boolean;
        resumeFromLastPosition?: boolean;
      } = {},
    ) => {
      const taskId = taskMeta.task_id || '';
      if (!taskId) {
        return;
      }
      const appendRestoreLog = options.appendRestoreLog ?? false;
      const resumeFromLastPosition = options.resumeFromLastPosition ?? false;
      const startOffset = resumeFromLastPosition ? lastLogPositionRef.current : 0;

      clearReconnectTimer();
      if (eventSourceRef.current) {
        intentionalDisconnectRef.current = true;
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      if (pollingRef.current) {
        clearInterval(pollingRef.current);
        pollingRef.current = null;
      }
      if (!resumeFromLastPosition) {
        reconnectAttemptRef.current = 0;
        lastLogPositionRef.current = 0;
      }

      persistActiveTask(taskMeta);
      setGenerating(true);
      setTaskStatus({
        task_id: taskId,
        status: taskMeta.status || 'running',
        progress: taskMeta.progress || 0,
        current_step: taskMeta.current_step || '正在恢复任务日志...',
      });

      setLogEntries((prev) => {
        if (!appendRestoreLog) {
          return prev;
        }
        const content = `已恢复任务 ${taskId} 的日志追踪`;
        if (prev.some((entry) => entry.content === content)) {
          return prev;
        }
        return [
          ...prev,
          {
            timestamp: new Date().toLocaleTimeString(),
            type: 'info',
            content,
          },
        ];
      });

      intentionalDisconnectRef.current = false;
      eventSourceRef.current = DocumentService.createLogStream(
        taskId,
        {
          offset: startOffset,
        },
        (data) => {
          switch (data.type) {
            case 'connected':
              reconnectAttemptRef.current = 0;
              setLogEntries((prev) => [
                ...prev,
                {
                  timestamp: new Date().toLocaleTimeString(),
                  type: 'info',
                  content: startOffset > 0 ? '日志流已重新连接' : '日志流已连接',
                },
              ]);
              break;
            case 'log':
              if (typeof data.position === 'number' && data.position >= 0) {
                lastLogPositionRef.current = data.position;
              }
              setLogEntries((prev) => [
                ...prev,
                {
                  timestamp: new Date().toLocaleTimeString(),
                  type: 'info',
                  content: data.content || '',
                },
              ]);
              break;
            case 'progress':
              upsertTask({
                id: taskId,
                task_id: taskId,
                doc_type: taskMeta.doc_type || '',
                topic: taskMeta.topic || '',
                status: 'running',
                progress: data.progress || 0,
                current_step: data.step || '处理中...',
                created_at: taskMeta.created_at,
              });
              setTaskStatus((prev) =>
                prev
                  ? {
                      ...prev,
                      status: 'running',
                      progress: data.progress || prev.progress,
                      current_step: data.step || prev.current_step,
                    }
                  : null,
              );
              break;
            case 'status':
              if (data.status === 'completed') {
                upsertTask({
                  id: taskId,
                  task_id: taskId,
                  doc_type: taskMeta.doc_type || '',
                  topic: taskMeta.topic || '',
                  status: 'completed',
                  progress: 100,
                  current_step: '生成完成',
                  created_at: taskMeta.created_at,
                });
                setTaskStatus((prev) =>
                  prev
                    ? { ...prev, status: 'completed', progress: 100, current_step: '生成完成' }
                    : null,
                );
                void syncTaskStatusOnce(taskMeta);
              } else if (data.status === 'failed') {
                upsertTask({
                  id: taskId,
                  task_id: taskId,
                  doc_type: taskMeta.doc_type || '',
                  topic: taskMeta.topic || '',
                  status: 'failed',
                  progress: data.progress || 0,
                  current_step: '生成失败',
                  created_at: taskMeta.created_at,
                });
                setTaskStatus((prev) =>
                  prev ? { ...prev, status: 'failed', current_step: '生成失败' } : null,
                );
                void syncTaskStatusOnce(taskMeta);
              }
              break;
            case 'done':
              setLogEntries((prev) => [
                ...prev,
                {
                  timestamp: new Date().toLocaleTimeString(),
                  type: 'info',
                  content: '日志流已结束',
                },
              ]);
              clearReconnectTimer();
              reconnectAttemptRef.current = 0;
              intentionalDisconnectRef.current = true;
              eventSourceRef.current?.close();
              eventSourceRef.current = null;
              void syncTaskStatusOnce(taskMeta).then((status) => {
                if (status !== 'completed' && status !== 'failed') {
                  startPolling(taskMeta);
                }
              });
              break;
            case 'error':
              setLogEntries((prev) => [
                ...prev,
                {
                  timestamp: new Date().toLocaleTimeString(),
                  type: 'error',
                  content: '错误: ' + (data.message || '未知错误'),
                },
              ]);
              break;
          }
        },
        (error) => {
          if (intentionalDisconnectRef.current) {
            return;
          }
          console.error('SSE error:', error);
          setLogEntries((prev) => [
            ...prev,
            {
              timestamp: new Date().toLocaleTimeString(),
              type: 'warning',
              content: '日志流连接中断，正在尝试重新连接...',
            },
          ]);
          intentionalDisconnectRef.current = true;
          eventSourceRef.current?.close();
          eventSourceRef.current = null;
          void syncTaskStatusOnce(taskMeta).then((status) => {
            if (status !== 'completed' && status !== 'failed') {
              startPolling(taskMeta);
              reconnectAttemptRef.current += 1;
              const reconnectDelay = Math.min(
                2000 * reconnectAttemptRef.current,
                10000,
              );
              clearReconnectTimer();
              reconnectTimerRef.current = window.setTimeout(() => {
                reconnectTimerRef.current = null;
                void syncTaskStatusOnce(taskMeta).then((latestStatus) => {
                  if (latestStatus === 'completed' || latestStatus === 'failed') {
                    return;
                  }
                  connectTaskTracking(taskMeta, {
                    resumeFromLastPosition: true,
                  });
                });
              }, reconnectDelay);
            }
          });
        },
      );
    },
    [clearReconnectTimer, persistActiveTask, startPolling, syncTaskStatusOnce, upsertTask],
  );

  const handleGenerate = async () => {
    if (!topic.trim()) {
      message.warning('请输入文档主题');
      return;
    }
    if (!selectedDocType) {
      message.warning('请选择文档类型');
      return;
    }

    const uploadedReferenceFiles = referenceFiles
      .map((file) => file.originFileObj)
      .filter(Boolean) as File[];

    clearReconnectTimer();
    if (eventSourceRef.current) {
      intentionalDisconnectRef.current = true;
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }

    setLogEntries([]);
    setShowLogPanel(false);

    try {
      setGenerating(true);
      setTaskStatus({
        task_id: '',
        status: 'pending',
        progress: 0,
        current_step: '正在提交任务...',
      });

      const res = await DocumentService.generateDocument({
        topic: topic.trim(),
        doc_type: selectedDocType,
        reference_files: uploadedReferenceFiles,
        reference_examples: selectedReferenceExamples,
        llm_config: selectedLlm
          ? {
              llm_id: selectedLlm,
            }
          : undefined,
      });

      if (res.code !== 0) {
        message.error(res.message || '生成失败');
        setGenerating(false);
        setTaskStatus(null);
        setShowLogPanel(false);
        return;
      }

      const taskId = res.data?.task_id;
      const currentTask: TaskItem = {
        id: taskId,
        task_id: taskId,
        doc_type: selectedDocType,
        topic: topic.trim(),
        status: 'pending',
        progress: 5,
        current_step: '任务已提交，等待处理...',
        created_at: new Date().toISOString(),
      };
      upsertTask(currentTask);
      persistActiveTask(currentTask);
      setTaskStatus({
        task_id: taskId,
        status: 'pending',
        progress: 5,
        current_step: '任务已提交，等待处理...',
      });

      setLogEntries((prev) => [
        ...prev,
        {
          timestamp: new Date().toLocaleTimeString(),
          type: 'info',
          content: '任务已提交，任务ID: ' + taskId,
        },
      ]);

      connectTaskTracking(currentTask);
    } catch (error) {
      console.error('Failed to generate document:', error);
      message.error('生成失败，请重试');
      setGenerating(false);
      setTaskStatus(null);
      setShowLogPanel(false);
      persistActiveTask(null);
    }
  };

  const handleDownload = async (task: TaskItem) => {
    if (task.status !== 'completed') {
      message.warning('文档尚未生成完成');
      return;
    }

    try {
      await DocumentService.downloadDocument(task.task_id);
    } catch (error) {
      console.error('Failed to download document:', error);
      message.error('下载失败');
    }
  };

  const handleDelete = async (task: TaskItem) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除文档 "${task.output_filename || task.topic}" 吗？`,
      onOk: async () => {
        try {
          const res = await DocumentService.deleteTask(task.task_id);
          if (res.code === 0) {
            if (previewContent?.taskId === task.task_id) {
              revokePreviewUrl();
              setPreviewContent(null);
            }
            message.success('删除成功');
            fetchTasks();
          } else {
            message.error(res.message || '删除失败');
          }
        } catch (error) {
          console.error('Failed to delete document:', error);
          message.error('删除失败');
        }
      },
    });
  };

  useEffect(() => {
    fetchDocTypes();
    fetchTasks();
  }, [fetchDocTypes, fetchTasks]);

  useEffect(() => {
    const activeTasks = tasks.filter((task) =>
      task.status === 'pending' || task.status === 'running',
    );

    if (activeTasks.length === 0) {
      persistActiveTask(null);
      setGenerating(false);
      lastLogPositionRef.current = 0;
      if (!generating && taskStatus?.status !== 'completed' && taskStatus?.status !== 'failed') {
        setTaskStatus(null);
      }
      return;
    }

    const persistedTask = readPersistedActiveTask();
    const restoreTask =
      activeTasks.find((task) => task.task_id === persistedTask?.task_id) || activeTasks[0];

    if (!restoreTask) {
      return;
    }

    if (taskStatus?.task_id === restoreTask.task_id && (eventSourceRef.current || pollingRef.current)) {
      return;
    }

    setLogEntries([]);
    connectTaskTracking(restoreTask, { appendRestoreLog: true });
  }, [connectTaskTracking, generating, persistActiveTask, readPersistedActiveTask, taskStatus?.status, taskStatus?.task_id, tasks]);

  useEffect(() => {
    if (logPanelRef.current && showLogPanel) {
      logPanelRef.current.scrollTop = logPanelRef.current.scrollHeight;
    }
  }, [logEntries, showLogPanel]);

  useEffect(() => {
    return () => {
      clearReconnectTimer();
      if (pollingRef.current) {
        clearInterval(pollingRef.current);
      }
      if (eventSourceRef.current) {
        intentionalDisconnectRef.current = true;
        eventSourceRef.current.close();
      }
      revokePreviewUrl();
    };
  }, [clearReconnectTimer, revokePreviewUrl]);

  useEffect(() => {
    if (llmList.length > 0 && !selectedLlm) {
      setSelectedLlm(llmList[0].llm_id || '');
    }
  }, [llmList, selectedLlm]);

  const formatFileSize = (bytes: number) => {
    if (!bytes) return '-';
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '-';
    return new Date(dateStr).toLocaleString('zh-CN');
  };

  const getDocIcon = (filename: string) => {
    if (filename?.endsWith('.docx')) return <FileTextOutlined style={{ color: '#1890ff' }} />;
    if (filename?.endsWith('.pptx')) return <FileTextOutlined style={{ color: '#fa8c16' }} />;
    if (filename?.endsWith('.xlsx')) return <FileTextOutlined style={{ color: '#52c41a' }} />;
    return <FileTextOutlined />;
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircleOutlined style={{ color: '#52c41a' }} />;
      case 'failed':
        return <CloseCircleOutlined style={{ color: '#ff4d4f' }} />;
      default:
        return <LoadingOutlined spin />;
    }
  };

  const getStatusTag = (status: string) => {
    switch (status) {
      case 'completed':
        return <Tag color="success">已完成</Tag>;
      case 'failed':
        return <Tag color="error">失败</Tag>;
      case 'running':
        return <Tag color="processing">生成中</Tag>;
      case 'pending':
        return <Tag>等待中</Tag>;
      default:
        return <Tag>{status}</Tag>;
    }
  };

  const selectedDocTypeInfo = docTypes.find((doc) => doc.id === selectedDocType);
  const completedTasks = tasks.filter((task) => task.status === 'completed');

  const handleUseReferenceExample = (key: string, exampleTopic: string) => {
    setSelectedReferenceExamples([key]);
    setTopic(exampleTopic);
  };

  const closePreview = () => {
    setPreviewVisible(false);
    revokePreviewUrl();
    setPreviewContent(null);
  };

  return (
    <Flex className={styles.docGenPage} vertical flex={1}>
      <div className={styles.header}>
        <div>
          <Title level={4} style={{ margin: 0 }}>
            <RocketOutlined style={{ marginRight: 8 }} />
            智能文档生成
          </Title>
          <Text type="secondary">可选上传外部参考资料，输入主题后生成标准文档</Text>
        </div>
      </div>

      <Flex className={styles.content} gap={24}>
        <Card className={styles.generateCard} loading={loading}>
          <Flex vertical gap={16}>
            <div>
              <Text strong>文档类型</Text>
              <Select
                style={{ width: '100%', marginTop: 8 }}
                value={selectedDocType}
                onChange={setSelectedDocType}
                disabled={generating}
                options={docTypes.map((doc) => ({
                  value: doc.id,
                  label: (
                    <Space>
                      <span>{doc.name}</span>
                      <Tag color="blue">{doc.output_ext.replace('.', '').toUpperCase()}</Tag>
                    </Space>
                  ),
                }))}
              />
              {selectedDocTypeInfo && (
                <Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0 }}>
                  {selectedDocTypeInfo.description}
                </Paragraph>
              )}
            </div>

            <Divider style={{ margin: '8px 0' }} />

            <div>
              <Text strong>外部参考资料</Text>
              <Upload
                multiple
                fileList={referenceFiles}
                beforeUpload={() => false}
                onChange={({ fileList }) => setReferenceFiles(fileList)}
                disabled={generating}
                accept=".doc,.docx,.md,.pdf,.txt"
                style={{ marginTop: 8 }}
              >
                <Button icon={<UploadOutlined />} disabled={generating}>
                  上传参考资料
                </Button>
              </Upload>
              <Space wrap style={{ marginTop: 8 }}>
                {REFERENCE_EXAMPLES.map((example) => (
                  <Button
                    key={example.key}
                    size="small"
                    type={
                      selectedReferenceExamples.includes(example.key)
                        ? 'primary'
                        : 'default'
                    }
                    onClick={() =>
                      handleUseReferenceExample(example.key, example.topic)
                    }
                    disabled={generating}
                  >
                    {example.label}
                  </Button>
                ))}
                {selectedReferenceExamples.length > 0 && (
                  <Button
                    size="small"
                    onClick={() => setSelectedReferenceExamples([])}
                    disabled={generating}
                  >
                    清除示例
                  </Button>
                )}
              </Space>
              <Paragraph
                type="secondary"
                style={{ marginTop: 8, marginBottom: 0 }}
              >
                支持上传多个 Word(doc/docx)、Markdown、PDF、TXT 文件；未上传时将直接基于主题生成，也可以选择示例资料辅助生成。
              </Paragraph>
            </div>

            <Divider style={{ margin: '8px 0' }} />

            <div>
              <Text strong>模型选择</Text>
              <Select
                style={{ width: '100%', marginTop: 8 }}
                value={selectedLlm}
                onChange={(value) => setSelectedLlm(value || '')}
                loading={llmLoading}
                disabled={generating}
                allowClear
                placeholder="默认使用当前账号可用模型"
                options={llmList.map((llm) => ({
                  value: llm.llm_id,
                  label: (
                    <Space>
                      <span>{llm.llm_name}</span>
                      <Text type="secondary">{llm.fid}</Text>
                    </Space>
                  ),
                }))}
              />
              <Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0 }}>
                可手动切换当前账号分配的聊天模型，不选时使用默认模型。
              </Paragraph>
            </div>

            <Divider style={{ margin: '8px 0' }} />

            <div>
              <Text strong>文档主题</Text>
              <Input.TextArea
                style={{ marginTop: 8 }}
                placeholder="请输入文档主题，例如：纯电动汽车、新能源重卡、某车型开发..."
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                disabled={generating}
                rows={4}
                maxLength={500}
                showCount
              />
            </div>

            {taskStatus && (
              <Card size="small" style={{ background: '#f5f5f5' }}>
                <Flex vertical gap={8}>
                  <Flex align="center" justify="space-between">
                    <Flex align="center" gap={8}>
                      {getStatusIcon(taskStatus.status)}
                      <Text strong>
                        {taskStatus.status === 'completed'
                          ? '生成完成'
                          : taskStatus.status === 'failed'
                            ? '生成失败'
                            : '正在生成'}
                      </Text>
                    </Flex>
                    <Button type="link" size="small" onClick={() => setShowLogPanel(!showLogPanel)}>
                      {showLogPanel ? '关闭日志' : '查看日志'}
                    </Button>
                  </Flex>
                  {taskStatus.status !== 'completed' && taskStatus.status !== 'failed' && (
                    <Progress percent={taskStatus.progress || 0} status="active" size="small" strokeColor="#1890ff" />
                  )}
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {taskStatus.current_step}
                  </Text>
                </Flex>
              </Card>
            )}

            <Button
              type="primary"
              size="large"
              icon={generating ? <LoadingOutlined /> : <RocketOutlined />}
              onClick={handleGenerate}
              loading={generating}
              disabled={generating}
              block
              style={{ height: 48 }}
            >
              {generating ? '生成中...' : '开始生成'}
            </Button>
          </Flex>
        </Card>

        <Card
          className={styles.docsListCard}
          title={
            <Space>
              <span>文档列表</span>
              <Badge count={completedTasks.length} style={{ backgroundColor: '#52c41a' }} title="已完成" />
              <Badge count={tasks.length - completedTasks.length} style={{ backgroundColor: '#1890ff' }} title="处理中" />
            </Space>
          }
          extra={
            <Button icon={<FileTextOutlined />} onClick={fetchTasks} disabled={generating}>
              刷新
            </Button>
          }
        >
          {tasks.length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={generating ? '正在等待生成完成...' : '暂无文档，请先生成'} />
          ) : (
            <List
              dataSource={tasks}
              renderItem={(task) => (
                <List.Item
                  key={task.task_id}
                  actions={[
                    <Button
                      key="preview"
                      icon={<EyeOutlined />}
                      size="small"
                      disabled={task.status !== 'completed'}
                      onClick={() => void loadPreview(task)}
                    >
                      预览
                    </Button>,
                    <Button
                      key="download"
                      type="primary"
                      icon={<DownloadOutlined />}
                      size="small"
                      disabled={task.status !== 'completed'}
                      onClick={() => void handleDownload(task)}
                    >
                      下载
                    </Button>,
                    <Button key="delete" danger icon={<DeleteOutlined />} size="small" onClick={() => void handleDelete(task)}>
                      删除
                    </Button>,
                  ]}
                >
                  <List.Item.Meta
                    avatar={getDocIcon(task.output_filename || '')}
                    title={
                      <Space>
                        <span>{task.output_filename || task.topic}</span>
                        {getStatusTag(task.status)}
                      </Space>
                    }
                    description={
                      <Space split={<Divider type="vertical" />}>
                        <Text type="secondary">{formatFileSize(task.file_size || 0)}</Text>
                        <Text type="secondary">{formatDate(task.created_at || '')}</Text>
                      </Space>
                    }
                  />
                </List.Item>
              )}
            />
          )}
        </Card>
      </Flex>

      <Modal
        title="生成日志"
        open={showLogPanel}
        onCancel={() => setShowLogPanel(false)}
        footer={[
          <Button key="clear" onClick={() => setLogEntries([])} disabled={generating}>
            清空
          </Button>,
          <Button key="close" type="primary" onClick={() => setShowLogPanel(false)}>
            关闭
          </Button>,
        ]}
        width={900}
      >
        <div
          ref={logPanelRef}
          style={{
            fontFamily: 'Monaco, Menlo, "Ubuntu Mono", monospace',
            fontSize: 12,
            lineHeight: 1.6,
            color: '#d4d4d4',
            maxHeight: '65vh',
            overflow: 'auto',
            padding: 12,
            background: '#0d0d0d',
            borderRadius: 8,
          }}
        >
          {logEntries.length === 0 ? (
            <Text style={{ color: '#666' }}>等待日志输出...</Text>
          ) : (
            logEntries.map((entry, index) => (
              <div key={index} style={{ marginBottom: 4 }}>
                <span style={{ color: '#666' }}>[{entry.timestamp}]</span>{' '}
                <span
                  style={{
                    color:
                      entry.type === 'error'
                        ? '#f48771'
                        : entry.type === 'warning'
                          ? '#cca700'
                          : entry.type === 'progress'
                            ? '#4ec9b0'
                            : '#dcdcdc',
                  }}
                >
                  {entry.content}
                </span>
              </div>
            ))
          )}
        </div>
      </Modal>

      <Modal
        title={previewContent?.title || '文档预览'}
        open={previewVisible}
        onCancel={closePreview}
        footer={[
          <Button key="close" onClick={closePreview}>
            关闭
          </Button>,
        ]}
        width={1000}
      >
        <Spin spinning={previewLoading}>
          {previewContent?.url ? (
            <iframe
              title={previewContent.title}
              src={previewContent.url}
              style={{
                width: '100%',
                height: '70vh',
                border: 0,
                background: '#f5f5f5',
              }}
            />
          ) : previewContent ? (
            <pre
              style={{
                maxHeight: '60vh',
                overflow: 'auto',
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
                background: '#f5f5f5',
                padding: 16,
                borderRadius: 8,
                fontSize: 13,
                lineHeight: 1.8,
              }}
            >
              {previewContent.content}
            </pre>
          ) : null}
        </Spin>
      </Modal>
    </Flex>
  );
};

export default DocGenPage;
