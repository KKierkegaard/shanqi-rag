import os
import re
import time
import uuid
import shutil
import threading
import subprocess
from pathlib import Path
from typing import Dict, Any

from flask import Flask, render_template, request, jsonify, send_file, abort
from werkzeug.utils import secure_filename
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent
# 默认直接使用 app.py 所在目录作为项目根目录，避免写死绝对路径。
# 需要时也可以通过环境变量 DOC_GEN_ROOT 覆盖。
DOC_GEN_ROOT = Path(os.environ.get('DOC_GEN_ROOT', BASE_DIR)).resolve()
RUNTIME_DIR = BASE_DIR / 'runtime'
PREVIEW_DIR = RUNTIME_DIR / 'preview'
OUTPUT_DIR = RUNTIME_DIR / 'output'
UPLOAD_DIR = RUNTIME_DIR / 'uploads'
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False
app.config['MAX_CONTENT_LENGTH'] = int(os.environ.get('DOC_GEN_MAX_UPLOAD_MB', '50')) * 1024 * 1024

ALLOWED_REFERENCE_EXTENSIONS = {'.md', '.markdown', '.txt', '.docx', '.pdf'}

DOC_TYPES: Dict[str, Dict[str, Any]] = {
    'a1': {
        'label': 'A1-0060-V2 产品开发建议书',
        'folder': 'a1',
        'script': 'a1.py',
        'template_preview': 'A1-0060-V2 产品开发建议书[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'a2-1': {
        'label': 'A2-0090-V2 市场调研报告',
        'folder': 'a2-1',
        'script': 'a2-1.py',
        'template_preview': 'A2-0090-V2 市场调研报告[模板+填写指南].pptx',
        'output_name': 'output.pptx',
        'kind': 'pptx',
    },
    'a2-2': {
        'label': 'A2-0180-V2 整车技术路线和初步方案',
        'folder': 'a2-2',
        'script': 'a2-2.py',
        'template_preview': 'A2-0180-V2 整车技术路线和初步方案[模板+填写指南].pptx',
        'output_name': 'output.pptx',
        'kind': 'pptx',
    },
    'a2-3': {
        'label': 'A2-0220-CPR3.1.3-V3 项目策划书',
        'folder': 'a2-3',
        'script': 'a2-3.py',
        'template_preview': 'A2-0220-CPR3.1.3-V3 项目策划书[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'a3': {
        'label': 'A3-0250-V2 初版质量目标',
        'folder': 'a3',
        'script': 'a3.py',
        'template_preview': 'A3-0250-V2 初版质量目标[模板+填写指南].xlsx',
        'output_name': 'output.xlsx',
        'kind': 'xlsx',
    },
    'a4': {
        'label': 'A4-0460-CPR3.1.10-V2 设计任务联系单',
        'folder': 'a4',
        'script': 'a4.py',
        'template_preview': 'A4-0460-CPR3.1.10-V2 设计任务联系单[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'a5': {
        'label': 'A5 E1-0870-V2 整车性能目标（VTS）冻结',
        'folder': 'a5',
        'script': 'a5.py',
        'template_preview': 'A5 E1-0870-V2 整车性能目标（VTS）冻结[模板+填写指南].xlsx',
        'output_name': 'output.xlsx',
        'kind': 'xlsx',
    },
    'e2': {
        'label': 'E2-1220-CPR3.1.21-V2 工艺同步开发工艺方案报告',
        'folder': 'e2',
        'script': 'e2.py',
        'template_preview': 'E2-1220-CPR3.1.21-V2 工艺同步开发工艺方案报告[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'e3': {
        'label': 'E3-1280-CPR3.1.27-V2 试验任务书',
        'folder': 'e3',
        'script': 'e3.py',
        'template_preview': 'E3-1280-CPR3.1.27-V2 试验任务书[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'e5': {
        'label': 'E5-生产准备门工作总结',
        'folder': 'e5',
        'script': 'e5.py',
        'template_preview': 'E5-生产准备门工作总结[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'e9-1': {
        'label': 'E9-2160-V2 项目预算执行报告',
        'folder': 'e9-1',
        'script': 'e9-1.py',
        'template_preview': 'E9-2160-V2 项目预算执行报告[模板+填写指南].docx',
        'output_name': 'output.docx',
        'kind': 'docx',
    },
    'e9-2': {
        'label': 'E9-2190-V2 项目商业化成功评价',
        'folder': 'e9-2',
        'script': 'e9-2.py',
        'template_preview': 'E9-2190-V2 XXXXX项目商业化成功评价[模板+填写指南].pptx',
        'output_name': 'output.pptx',
        'kind': 'pptx',
    },
}

JOBS: Dict[str, Dict[str, Any]] = {}

PROGRESS_RULES = [
    (re.compile(r'outline', re.I), 10, '已完成全文规划'),
    (re.compile(r'正在生成\s*P1|P1\s*生成完成', re.I), 18, '正在生成章节 P1'),
    (re.compile(r'正在生成\s*P2|P2\s*生成完成', re.I), 26, '正在生成章节 P2'),
    (re.compile(r'正在生成\s*P3|P3\s*生成完成', re.I), 34, '正在生成章节 P3'),
    (re.compile(r'正在生成\s*P4|P4\s*生成完成', re.I), 42, '正在生成章节 P4'),
    (re.compile(r'正在生成\s*P5|P5\s*生成完成', re.I), 50, '正在生成章节 P5'),
    (re.compile(r'正在生成\s*P6|P6\s*生成完成', re.I), 58, '正在生成章节 P6'),
    (re.compile(r'正在生成\s*P7|P7\s*生成完成', re.I), 66, '正在生成章节 P7'),
    (re.compile(r'正在生成\s*P8|P8\s*生成完成', re.I), 74, '正在生成章节 P8'),
    (re.compile(r'正在生成\s*P9|P9\s*生成完成', re.I), 82, '正在生成章节 P9'),
    (re.compile(r'关键指标表生成完成', re.I), 88, '关键指标表已生成'),
    (re.compile(r'销量表生成完成', re.I), 92, '销量表已生成'),
    (re.compile(r'开始回填表格到模板|开始回填正文到模板', re.I), 95, '正在回填模板'),
    (re.compile(r'文档已保存为|Document saved|output file|=+', re.I), 100, '文档已生成'),
]


def ensure_office_available() -> None:
    if shutil.which('soffice') is None and shutil.which('libreoffice') is None:
        raise RuntimeError('未找到 LibreOffice/soffice，请先安装 LibreOffice。')


def get_soffice_bin() -> str:
    return shutil.which('soffice') or shutil.which('libreoffice') or 'soffice'


def convert_to_pdf(input_path: Path, output_dir: Path) -> Path:
    ensure_office_available()
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        get_soffice_bin(),
        '--headless',
        '--convert-to', 'pdf',
        '--outdir', str(output_dir),
        str(input_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout or 'LibreOffice 转 PDF 失败')
    pdf_path = output_dir / f'{input_path.stem}.pdf'
    if not pdf_path.exists():
        raise RuntimeError('PDF 转换完成，但未找到输出文件')
    return pdf_path


def pdf_page_count(pdf_path: Path) -> int:
    reader = PdfReader(str(pdf_path))
    return len(reader.pages)


def get_doc_meta(doc_type: str) -> Dict[str, Any]:
    meta = DOC_TYPES.get(doc_type)
    if not meta:
        abort(404, '不支持的文档类型')
    return meta


def sanitize_job_id(job_id: str) -> str:
    return secure_filename(job_id)


def build_template_pdf(doc_type: str) -> Path:
    meta = get_doc_meta(doc_type)
    folder = DOC_GEN_ROOT / meta['folder']
    template_path = folder / meta['template_preview']
    if not template_path.exists():
        raise FileNotFoundError(f'模板不存在: {template_path}')
    cache_dir = PREVIEW_DIR / meta['folder'] / 'template'
    pdf_path = cache_dir / f'{template_path.stem}.pdf'
    if not pdf_path.exists() or pdf_path.stat().st_mtime < template_path.stat().st_mtime:
        convert_to_pdf(template_path, cache_dir)
    return pdf_path


def parse_progress(line: str, job: Dict[str, Any]) -> None:
    for pattern, progress, message in PROGRESS_RULES:
        if pattern.search(line):
            if progress >= job['progress']:
                job['progress'] = progress
                job['message'] = message
            break
    job['logs'].append(line)
    job['logs'] = job['logs'][-200:]


def normalize_output_file(folder: Path, meta: Dict[str, Any]) -> Path:
    expected = folder / meta['output_name']
    if expected.exists():
        return expected

    kind = meta.get('kind', 'docx')
    candidates = [
        path for path in folder.glob(f'*.{kind}')
        if '模版' not in path.name and '[模板+填写指南]' not in path.name and '源文档' not in path.name
    ]
    if not candidates:
        return expected
    latest = max(candidates, key=lambda path: path.stat().st_mtime)
    shutil.copy2(latest, expected)
    return expected


def save_reference_uploads(job_id: str):
    upload_dir = UPLOAD_DIR / job_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_files = []
    for storage in request.files.getlist('references'):
        if not storage or not storage.filename:
            continue
        original_name = storage.filename
        suffix = Path(original_name).suffix.lower()
        if suffix not in ALLOWED_REFERENCE_EXTENSIONS:
            raise ValueError(f'参考资料格式不支持: {original_name}')
        safe_name = secure_filename(original_name) or f'reference{len(saved_files) + 1}{suffix}'
        target = upload_dir / safe_name
        storage.save(target)
        saved_files.append(str(target))
    return saved_files


def run_generation(job_id: str, doc_type: str, topic: str, reference_files=None) -> None:
    job = JOBS[job_id]
    meta = get_doc_meta(doc_type)
    folder = DOC_GEN_ROOT / meta['folder']
    script_path = folder / meta['script']
    output_file = folder / meta['output_name']
    reference_files = reference_files or []

    job['status'] = 'running'
    job['message'] = '任务已启动'
    job['progress'] = 5
    start_time = time.time()

    try:
        if not script_path.exists():
            raise FileNotFoundError(f'脚本不存在: {script_path}')

        default_python = BASE_DIR / '.venv' / 'bin' / 'python'
        python_bin = os.environ.get('DOC_GEN_PYTHON') or (str(default_python) if default_python.exists() else 'python')
        env = os.environ.copy()
        env['DOC_GEN_REFERENCE_FILES'] = os.pathsep.join(reference_files)
        proc = subprocess.Popen(
            [python_bin, str(script_path.name)],
            cwd=str(folder),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True,
        )

        assert proc.stdin is not None
        proc.stdin.write(topic + '\n')
        proc.stdin.flush()
        proc.stdin.close()

        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if line:
                parse_progress(line, job)

        return_code = proc.wait()
        if return_code != 0:
            raise RuntimeError(f'生成脚本退出码异常: {return_code}')

        output_file = normalize_output_file(folder, meta)
        if not output_file.exists():
            raise FileNotFoundError(f'生成完成，但未找到输出文件: {output_file}')

        job_dir = OUTPUT_DIR / doc_type / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        saved_output = job_dir / output_file.name
        shutil.copy2(output_file, saved_output)
        output_pdf = convert_to_pdf(saved_output, job_dir)
        pages = pdf_page_count(output_pdf)
        elapsed = round(time.time() - start_time, 2)

        job.update({
            'status': 'done',
            'progress': 100,
            'message': '生成完成',
            'elapsed_seconds': elapsed,
            'page_count': pages,
            'output_file': str(saved_output),
            'output_pdf': str(output_pdf),
            'download_name': output_file.name,
        })
    except Exception as exc:
        job.update({
            'status': 'failed',
            'message': f'生成失败: {exc}',
            'error': str(exc),
            'elapsed_seconds': round(time.time() - start_time, 2),
        })


@app.route('/')
def index():
    return render_template('index.html', doc_types=DOC_TYPES)


@app.route('/api/doc-types')
def api_doc_types():
    return jsonify(DOC_TYPES)


@app.route('/api/template-preview/<doc_type>')
def api_template_preview(doc_type: str):
    pdf_path = build_template_pdf(doc_type)
    return send_file(pdf_path, mimetype='application/pdf', download_name=pdf_path.name)


@app.route('/api/generate', methods=['POST'])
def api_generate():
    if request.content_type and request.content_type.startswith('multipart/form-data'):
        doc_type = request.form.get('doc_type', '').strip()
        topic = request.form.get('topic', '').strip()
    else:
        payload = request.get_json(silent=True) or {}
        doc_type = payload.get('doc_type', '').strip()
        topic = payload.get('topic', '').strip()

    if doc_type not in DOC_TYPES:
        return jsonify({'error': '请选择正确的文档类型'}), 400
    if not topic:
        return jsonify({'error': '请输入主题'}), 400

    job_id = str(uuid.uuid4())
    try:
        reference_files = save_reference_uploads(job_id) if request.files else []
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    JOBS[job_id] = {
        'id': job_id,
        'doc_type': doc_type,
        'topic': topic,
        'reference_files': reference_files,
        'reference_count': len(reference_files),
        'status': 'queued',
        'progress': 0,
        'message': f'等待执行，参考资料 {len(reference_files)} 个',
        'logs': [],
        'created_at': time.time(),
    }
    thread = threading.Thread(target=run_generation, args=(job_id, doc_type, topic, reference_files), daemon=True)
    thread.start()
    return jsonify({'job_id': job_id})


@app.route('/api/status/<job_id>')
def api_status(job_id: str):
    job_id = sanitize_job_id(job_id)
    job = JOBS.get(job_id)
    if not job:
        return jsonify({'error': '任务不存在'}), 404

    response = {
        'id': job['id'],
        'status': job['status'],
        'progress': job.get('progress', 0),
        'message': job.get('message', ''),
        'elapsed_seconds': job.get('elapsed_seconds'),
        'page_count': job.get('page_count'),
        'reference_count': job.get('reference_count', 0),
        'logs': job.get('logs', [])[-10:],
    }

    if job['status'] == 'done':
        response['preview_url'] = f'/api/preview/{job_id}'
        response['download_url'] = f'/api/download/{job_id}'
        response['download_name'] = job.get('download_name')
    if job['status'] == 'failed':
        response['error'] = job.get('error')
    return jsonify(response)


@app.route('/api/preview/<job_id>')
def api_preview(job_id: str):
    job_id = sanitize_job_id(job_id)
    job = JOBS.get(job_id)
    if not job or job.get('status') != 'done' or not job.get('output_pdf'):
        return jsonify({'error': '预览文件不存在'}), 404
    return send_file(job['output_pdf'], mimetype='application/pdf', download_name=Path(job['output_pdf']).name)


@app.route('/api/download/<job_id>')
def api_download(job_id: str):
    job_id = sanitize_job_id(job_id)
    job = JOBS.get(job_id)
    if not job or job.get('status') != 'done' or not job.get('output_file'):
        return jsonify({'error': '下载文件不存在'}), 404
    return send_file(job['output_file'], as_attachment=True, download_name=job.get('download_name'))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
