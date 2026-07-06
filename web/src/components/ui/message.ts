import i18n from '@/locales/config';
import { toast } from 'sonner';

const duration = { duration: 1500 };

const EXACT_MAP: Record<string, string> = {
  Error: '错误',
  error: '错误',
  'Failed to fetch': '网络请求失败',
  'Please select': '请选择',
  'Failed to load file': '文件加载失败',
  'Failed to load image': '图片加载失败',
  'Failed to load video': '视频加载失败',
  'Document parsing failed': '文档解析失败',
  'CSV file parse failed': 'CSV 文件解析失败',
  'ppt parse failed': 'PPT 解析失败',
  'file load failed': '文件加载失败',
  'Upload failed': '上传失败',
  'Authorization failed.': '授权失败。',
  'Unable to retrieve authorization result.': '无法获取授权结果。',
  'Unable to read the uploaded file.': '无法读取上传文件。',
  'No Google credential file detected.': '未检测到 Google 凭证文件。',
  'Failed to start browser authorization.': '启动浏览器授权失败。',
  'Invalid JSON file.': 'JSON 文件无效。',
  'Incorrect data format': '数据格式不正确',
  'The name cannot be repeated': '名称不能重复',
  'Retrieval failed. Please try again.': '检索失败，请重试。',
  'Failed to send email': '发送邮件失败',
  'User registration is disabled': '当前已关闭用户注册',
};

const hasCjk = (text: string) => /[\u4e00-\u9fff]/.test(text);

export const translateUserMessage = (msg?: string) => {
  const text = (msg || '').trim();
  if (!text || hasCjk(text)) return text;

  if (EXACT_MAP[text]) return EXACT_MAP[text];

  const lower = text.toLowerCase();
  if (EXACT_MAP[lower]) return EXACT_MAP[lower];

  if (text.startsWith('Failed to ')) {
    return `操作失败：${text.slice('Failed to '.length)}`;
  }
  if (text.startsWith('Unable to ')) {
    return `无法${text.slice('Unable to '.length)}`;
  }
  if (text.startsWith('Please ')) {
    return `请${text.slice('Please '.length)}`;
  }
  if (text.includes('not found')) {
    return '未找到相关内容';
  }
  if (text.includes('invalid')) {
    return '输入无效';
  }
  if (text.includes('error')) {
    return '发生错误';
  }

  return text;
};

const wrap = (fn: (msg: string, opts?: Record<string, unknown>) => void) =>
  (msg: string, opts?: Record<string, unknown>) =>
    fn(translateUserMessage(msg) || i18n.t('message.requestError'), opts);

const message = {
  success: wrap((msg, opts) =>
    toast.success(msg, {
      position: 'top-center',
      closeButton: false,
      ...duration,
      ...opts,
    }),
  ),
  error: wrap((msg, opts) =>
    toast.error(msg, {
      position: 'top-center',
      closeButton: false,
      ...duration,
      ...opts,
    }),
  ),
  warning: wrap((msg, opts) =>
    toast.warning(msg, {
      position: 'top-center',
      closeButton: false,
      ...duration,
      ...opts,
    }),
  ),
  info: wrap((msg, opts) =>
    toast.info(msg, {
      position: 'top-center',
      closeButton: false,
      ...duration,
      ...opts,
    }),
  ),
};

export default message;
