const docTypeEl = document.getElementById('docType');
const docTypeNameEl = document.getElementById('docTypeName');
const topicEl = document.getElementById('topic');
const referencesEl = document.getElementById('references');
const referenceListEl = document.getElementById('referenceList');
const loadTemplateBtn = document.getElementById('loadTemplateBtn');
const openResultBtn = document.getElementById('openResultBtn');
const previewResultBtn = document.getElementById('previewResultBtn');
const generateBtn = document.getElementById('generateBtn');
const pdfViewer = document.getElementById('pdfViewer');
const viewerTitle = document.getElementById('viewerTitle');
const viewerSubTitle = document.getElementById('viewerSubTitle');
const previewModal = document.getElementById('previewModal');
const closeModalBtn = document.getElementById('closeModalBtn');
const modalMask = document.getElementById('modalMask');
const statusText = document.getElementById('statusText');
const progressText = document.getElementById('progressText');
const progressInner = document.getElementById('progressInner');
const pageCountEl = document.getElementById('pageCount');
const elapsedEl = document.getElementById('elapsed');
const metricsEl = document.getElementById('metrics');
const logsEl = document.getElementById('logs');
const downloadLink = document.getElementById('downloadLink');
const resultActions = document.getElementById('resultActions');
const toggleLogsBtn = document.getElementById('toggleLogsBtn');

let currentJobId = null;
let currentResultPreviewUrl = '';
let pollTimer = null;

function setProgress(progress, text) {
  const value = Math.max(0, Math.min(100, progress || 0));
  progressInner.style.width = `${value}%`;
  progressText.textContent = `${value}%`;
  if (text) statusText.textContent = text;
}

function updateDocTypeName() {
  const docType = docTypeEl.value;
  const item = window.__DOC_TYPES__[docType];
  docTypeNameEl.textContent = item ? item.label : '-';
}

function openPreview(url, title, subtitle) {
  pdfViewer.src = url;
  viewerTitle.textContent = title;
  viewerSubTitle.textContent = subtitle;
  previewModal.classList.remove('hidden');
  document.body.classList.add('modal-open');
}

function closePreview() {
  pdfViewer.src = '';
  previewModal.classList.add('hidden');
  document.body.classList.remove('modal-open');
}

function updateLogs(lines) {
  logsEl.textContent = (lines || []).join('\n');
}

function loadTemplatePreview() {
  const docType = docTypeEl.value;
  const item = window.__DOC_TYPES__[docType];
  openPreview(`/api/template-preview/${docType}`, `${item.label} 模板预览`, '当前展示的是模板或填写指南转成的 PDF。');
}

async function startGeneration() {
  const docType = docTypeEl.value;
  const topic = topicEl.value.trim();
  if (!topic) {
    alert('请输入主题');
    return;
  }

  currentResultPreviewUrl = '';
  openResultBtn.disabled = true;
  resultActions.classList.add('hidden');
  metricsEl.classList.add('hidden');
  pageCountEl.textContent = '-';
  elapsedEl.textContent = '-';
  logsEl.textContent = '';
  setProgress(0, '正在创建任务');

  const formData = new FormData();
  formData.append('doc_type', docType);
  formData.append('topic', topic);
  Array.from(referencesEl.files || []).forEach((file) => {
    formData.append('references', file);
  });

  const res = await fetch('/api/generate', {
    method: 'POST',
    body: formData
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.error || '创建任务失败');
    return;
  }
  currentJobId = data.job_id;
  beginPolling();
}

async function pollStatus() {
  if (!currentJobId) return;
  const res = await fetch(`/api/status/${currentJobId}`);
  const data = await res.json();
  if (!res.ok) {
    setProgress(0, data.error || '查询任务失败');
    stopPolling();
    return;
  }

  const referenceSuffix = typeof data.reference_count === 'number'
    ? `（参考资料 ${data.reference_count} 个）`
    : '';
  setProgress(data.progress, `${data.message || ''}${referenceSuffix}`);
  updateLogs(data.logs);

  if (data.status === 'done') {
    stopPolling();
    metricsEl.classList.remove('hidden');
    resultActions.classList.remove('hidden');
    pageCountEl.textContent = data.page_count ?? '-';
    elapsedEl.textContent = data.elapsed_seconds ? `${data.elapsed_seconds} 秒` : '-';
    downloadLink.href = data.download_url;
    downloadLink.textContent = `下载 ${data.download_name || '生成文档'}`;
    currentResultPreviewUrl = data.preview_url;
    openResultBtn.disabled = false;
  } else if (data.status === 'failed') {
    stopPolling();
    alert(data.error || '生成失败');
  }
}

function updateReferenceList() {
  const files = Array.from(referencesEl.files || []);
  if (!files.length) {
    referenceListEl.textContent = '未选择参考资料';
    return;
  }
  referenceListEl.textContent = files
    .map((file) => `${file.name} (${Math.ceil(file.size / 1024)} KB)`)
    .join('\n');
}

function beginPolling() {
  stopPolling();
  pollStatus();
  pollTimer = setInterval(pollStatus, 1500);
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

loadTemplateBtn.addEventListener('click', loadTemplatePreview);
openResultBtn.addEventListener('click', () => {
  if (!currentResultPreviewUrl) return;
  const item = window.__DOC_TYPES__[docTypeEl.value];
  openPreview(currentResultPreviewUrl, `${item.label} 结果预览`, '生成完成后自动转换为 PDF，可在线查看。');
});
previewResultBtn.addEventListener('click', () => {
  if (!currentResultPreviewUrl) return;
  const item = window.__DOC_TYPES__[docTypeEl.value];
  openPreview(currentResultPreviewUrl, `${item.label} 结果预览`, '生成完成后自动转换为 PDF，可在线查看。');
});
generateBtn.addEventListener('click', startGeneration);
docTypeEl.addEventListener('change', updateDocTypeName);
referencesEl.addEventListener('change', updateReferenceList);
closeModalBtn.addEventListener('click', closePreview);
modalMask.addEventListener('click', closePreview);
toggleLogsBtn.addEventListener('click', () => {
  logsEl.classList.toggle('collapsed');
});
window.addEventListener('beforeunload', stopPolling);

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !previewModal.classList.contains('hidden')) {
    closePreview();
  }
});

updateDocTypeName();
updateReferenceList();
