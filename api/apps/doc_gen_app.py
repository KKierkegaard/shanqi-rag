#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
"""
文档生成模块
"""

import os
import sys
import uuid
import logging
import tempfile
import threading
import json
import shutil
import subprocess
import queue
from io import BytesIO
from urllib.parse import quote
from datetime import datetime
from pathlib import Path
import requests
from quart import request, send_file, Blueprint

from api.apps import login_required, current_user
from api.utils.api_utils import server_error_response, get_json_result, get_data_error_result

page_name = "doc_gen"
manager = Blueprint(page_name, __name__)

logger = logging.getLogger(page_name)

# 任务状态存储
_task_store = {}
_task_lock = threading.Lock()
STALE_TASK_TIMEOUT_SECONDS = int(os.environ.get("DOC_GEN_STALE_TASK_TIMEOUT_SECONDS", "180"))
PENDING_TASK_TIMEOUT_SECONDS = int(os.environ.get("DOC_GEN_PENDING_TASK_TIMEOUT_SECONDS", "86400"))
DOC_GEN_MAX_WORKERS = max(1, int(os.environ.get("DOC_GEN_MAX_WORKERS", "3")))
DOC_GEN_QUEUE_LIMIT = max(DOC_GEN_MAX_WORKERS, int(os.environ.get("DOC_GEN_QUEUE_LIMIT", "100")))
DOC_GEN_PER_USER_LIMIT = max(1, int(os.environ.get("DOC_GEN_PER_USER_LIMIT", "2")))
DOC_GEN_PER_USER_QUEUE_LIMIT = max(DOC_GEN_PER_USER_LIMIT, int(os.environ.get("DOC_GEN_PER_USER_QUEUE_LIMIT", "10")))
DEFAULT_GOTENBERG_REQUEST_TIMEOUT_SECONDS = 600.0
_docgen_queue: queue.Queue[dict] = queue.Queue(maxsize=DOC_GEN_QUEUE_LIMIT)
_docgen_queue_lock = threading.Lock()
_docgen_queued_task_ids: list[str] = []
_docgen_workers_started = False
_docgen_cancelled_task_ids: set[str] = set()
_docgen_running_generators: dict[str, object] = {}
REFERENCE_EXAMPLES = {
    "fuel": {
        "name": "燃油重卡知识库",
        "topic": "燃油重卡",
        "path": "燃油重卡知识库.md",
    },
    "new_energy": {
        "name": "LNG及新能源重卡知识库",
        "topic": "新能源重卡",
        "path": "LNG及新能源重卡知识库.md",
    },
}
SUPPORTED_REFERENCE_EXTS = {".txt", ".md", ".doc", ".docx", ".pdf"}


def get_gotenberg_request_timeout() -> float:
    raw_value = os.environ.get(
        "GOTENBERG_REQUEST_TIMEOUT_SECONDS",
        str(int(DEFAULT_GOTENBERG_REQUEST_TIMEOUT_SECONDS)),
    )
    try:
        return max(float(raw_value), 1.0)
    except (TypeError, ValueError):
        return DEFAULT_GOTENBERG_REQUEST_TIMEOUT_SECONDS


def get_doc_gen_new_dir() -> Path:
    """获取 doc_gen_new 目录"""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return Path(base_dir) / "doc_gen_new"


def get_user_output_dir(user_id: str) -> Path:
    """获取用户输出目录"""
    output_dir = get_doc_gen_new_dir() / "output" / user_id
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def get_reference_dir(task_id: str) -> Path:
    reference_dir = get_doc_gen_new_dir() / "output" / "references" / task_id
    reference_dir.mkdir(parents=True, exist_ok=True)
    return reference_dir


def decode_text_file(binary: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gb18030"):
        try:
            return binary.decode(encoding)
        except UnicodeDecodeError:
            continue
    return binary.decode("utf-8", errors="ignore")


def extract_docx_text(binary: bytes) -> str:
    from docx import Document

    doc = Document(BytesIO(binary))
    parts = [paragraph.text.strip() for paragraph in doc.paragraphs if paragraph.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def extract_doc_text(filename: str, binary: bytes) -> str:
    converter = shutil.which("soffice") or shutil.which("libreoffice")
    if not converter:
        raise ValueError("读取 doc 文件需要安装 LibreOffice/soffice，请改传 docx、md、pdf 或 txt")

    with tempfile.TemporaryDirectory(prefix="doc_gen_ref_") as temp_dir:
        temp_path = Path(temp_dir)
        source_path = temp_path / Path(filename).name
        source_path.write_bytes(binary)
        subprocess.run(
            [
                converter,
                "--headless",
                "--convert-to",
                "docx",
                "--outdir",
                str(temp_path),
                str(source_path),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
        )
        docx_path = source_path.with_suffix(".docx")
        if not docx_path.exists():
            candidates = list(temp_path.glob("*.docx"))
            if not candidates:
                raise ValueError(f"doc 文件转换失败: {filename}")
            docx_path = candidates[0]
        return extract_docx_text(docx_path.read_bytes())


def extract_pdf_text(binary: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(binary))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text.strip())
    return "\n\n".join(pages)


def extract_reference_text(filename: str, binary: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md"}:
        return decode_text_file(binary)
    if ext == ".doc":
        return extract_doc_text(filename, binary)
    if ext == ".docx":
        return extract_docx_text(binary)
    if ext == ".pdf":
        return extract_pdf_text(binary)
    raise ValueError(f"不支持的参考资料格式: {ext or filename}")


def parse_reference_examples(raw_value) -> list[str]:
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        return [str(item) for item in raw_value if item]
    try:
        value = json.loads(raw_value)
        if isinstance(value, list):
            return [str(item) for item in value if item]
        if isinstance(value, str):
            return [value]
    except Exception:
        pass
    return [item.strip() for item in str(raw_value).split(",") if item.strip()]


def build_reference_file(task_id: str, uploaded_files=None, example_keys=None) -> tuple[str | None, list[str]]:
    reference_parts = []
    reference_names = []

    for key in example_keys or []:
        example = REFERENCE_EXAMPLES.get(key)
        if not example:
            continue
        example_path = get_doc_gen_new_dir() / example["path"]
        if not example_path.exists():
            raise FileNotFoundError(f"示例知识文件不存在: {example_path}")
        text = example_path.read_text(encoding="utf-8").strip()
        if text:
            reference_parts.append(f"【参考资料：{example['name']}】\n{text}")
            reference_names.append(example["name"])

    reference_dir = get_reference_dir(task_id)
    for file_obj in uploaded_files or []:
        if not file_obj or not file_obj.filename:
            continue
        filename = Path(file_obj.filename).name
        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_REFERENCE_EXTS:
            raise ValueError(f"参考资料仅支持 Word(doc/docx)、Markdown(md)、PDF(pdf)、TXT(txt): {filename}")
        binary = file_obj.read()
        if not binary:
            continue
        text = extract_reference_text(filename, binary).strip()
        if not text:
            continue
        (reference_dir / filename).write_bytes(binary)
        reference_parts.append(f"【参考资料：{filename}】\n{text}")
        reference_names.append(filename)

    if not reference_parts:
        return None, []

    reference_file = reference_dir / "reference.txt"
    reference_file.write_text("\n\n".join(reference_parts), encoding="utf-8")
    return str(reference_file), reference_names


def get_generator_python() -> str:
    """获取 Python 解释器路径"""
    # doc_gen_app.py 在 api/apps/ 下，parent.parent.parent 是 ragflow 根目录
    script_dir = Path(__file__).resolve().parent.parent.parent
    return str(script_dir / ".venv" / "bin" / "python")


def get_log_dir() -> Path:
    """获取日志目录"""
    log_dir = get_doc_gen_new_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def get_task_log_file(task_id: str) -> str:
    """获取任务日志文件路径"""
    return str(get_log_dir() / f"{task_id}.log")


def get_task_store_file() -> Path:
    """获取持久化任务记录文件路径"""
    output_root = get_doc_gen_new_dir() / "output"
    output_root.mkdir(parents=True, exist_ok=True)
    return output_root / "tasks.json"


def load_task_store() -> dict:
    """从磁盘加载任务记录；服务重启后未完成任务标记为中断。"""
    store_file = get_task_store_file()
    if not store_file.exists():
        return {}
    try:
        with open(store_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        for task in data.values():
            if task.get("status") in {"pending", "running"}:
                task["status"] = "failed"
                task["error"] = "服务重启，生成任务已中断，请重新生成"
                task["current_step"] = "任务已中断"
        return data
    except Exception as e:
        logger.exception(f"Failed to load doc generation task store: {e}")
        return {}


def persist_task_store_unlocked() -> None:
    """保存任务记录。调用方应持有 _task_lock。"""
    try:
        store_file = get_task_store_file()
        tmp_file = store_file.with_suffix(".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(_task_store, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, store_file)
    except Exception as e:
        logger.exception(f"Failed to persist doc generation task store: {e}")


_task_store.update(load_task_store())


# ============================================================
# 文档类型定义
# ============================================================

DOC_TYPES = {
    "a1": {
        "id": "a1",
        "name": "产品开发建议书",
        "description": "生成完整的产品开发建议书 Word 文档",
        "output_ext": ".docx",
    },
    "a2-1": {
        "id": "a2-1",
        "name": "市场调研报告",
        "description": "生成市场调研报告 PPT 文档",
        "output_ext": ".pptx",
    },
    "a2-2": {
        "id": "a2-2",
        "name": "整车技术路线与初步方案",
        "description": "生成整车技术路线 PPT 文档",
        "output_ext": ".pptx",
    },
    "a2-3": {
        "id": "a2-3",
        "name": "项目策划书",
        "description": "生成项目策划书 Word 文档",
        "output_ext": ".docx",
    },
    "a3": {
        "id": "a3",
        "name": "初版质量目标",
        "description": "生成初版质量目标 Excel 文档",
        "output_ext": ".xlsx",
    },
    "a4": {
        "id": "a4",
        "name": "设计任务联系单",
        "description": "生成设计任务联系单 Word 文档",
        "output_ext": ".docx",
    },
    "a5": {
        "id": "a5",
        "name": "整车性能目标（VTS）冻结",
        "description": "生成整车性能目标 Excel 文档",
        "output_ext": ".xlsx",
    },
    "e2": {
        "id": "e2",
        "name": "工艺同步开发工艺方案报告",
        "description": "生成工艺同步开发工艺方案报告 Word 文档",
        "output_ext": ".docx",
    },
    "e3": {
        "id": "e3",
        "name": "试验任务书",
        "description": "生成试验任务书 Word 文档",
        "output_ext": ".docx",
    },
    "e5": {
        "id": "e5",
        "name": "生产准备门工作总结",
        "description": "生成生产准备门工作总结 Word 文档",
        "output_ext": ".docx",
    },
    "e9-1": {
        "id": "e9-1",
        "name": "项目预算执行报告",
        "description": "生成项目预算执行报告 Word 文档",
        "output_ext": ".docx",
    },
    "e9-2": {
        "id": "e9-2",
        "name": "商业化成功评价",
        "description": "生成商业化成功评价 PPT 文档",
        "output_ext": ".pptx",
    },
}


# ============================================================
# 任务状态管理
# ============================================================

def get_task_status(task_id: str) -> dict:
    with _task_lock:
        task = _task_store.get(task_id, {})
        if task:
            refresh_stale_task_unlocked(task_id, task)
        return task.copy() if task else {}


def update_task_status(task_id: str, **kwargs) -> None:
    with _task_lock:
        if task_id in _docgen_cancelled_task_ids and task_id not in _task_store:
            return
        if task_id not in _task_store:
            _task_store[task_id] = {"task_id": task_id}
        kwargs["updated_timestamp"] = datetime.now().timestamp()
        _task_store[task_id].update(kwargs)
        persist_task_store_unlocked()


def is_docgen_task_cancelled(task_id: str | None) -> bool:
    if not task_id:
        return True
    with _task_lock:
        return task_id in _docgen_cancelled_task_ids


def should_skip_docgen_job(task_id: str | None) -> bool:
    if not task_id:
        return True
    with _task_lock:
        return task_id in _docgen_cancelled_task_ids or task_id not in _task_store


def clear_docgen_cancelled_task(task_id: str | None) -> None:
    if not task_id:
        return
    with _task_lock:
        _docgen_cancelled_task_ids.discard(task_id)


def remove_docgen_queued_task(task_id: str | None) -> None:
    if not task_id:
        return
    with _docgen_queue_lock:
        while task_id in _docgen_queued_task_ids:
            _docgen_queued_task_ids.remove(task_id)


def cancel_docgen_task(task_id: str) -> None:
    """标记任务取消，并尝试终止正在运行的生成器/子进程。"""
    with _task_lock:
        _docgen_cancelled_task_ids.add(task_id)
        generator = _docgen_running_generators.get(task_id)

    remove_docgen_queued_task(task_id)

    if generator and hasattr(generator, "cancel"):
        try:
            generator.cancel()
        except Exception as e:
            logger.warning("Failed to cancel doc generation task %s: %s", task_id, e)


def register_docgen_generator(task_id: str, generator: object) -> bool:
    with _task_lock:
        if task_id in _docgen_cancelled_task_ids or task_id not in _task_store:
            return False
        _docgen_running_generators[task_id] = generator
        return True


def unregister_docgen_generator(task_id: str) -> None:
    with _task_lock:
        _docgen_running_generators.pop(task_id, None)


def get_user_tasks(user_id: str) -> list:
    with _task_lock:
        tasks = []
        for task_id, task in _task_store.items():
            refresh_stale_task_unlocked(task_id, task)
            if task.get("user_id") == user_id:
                tasks.append(task.copy())
        return tasks


def count_user_active_tasks_unlocked(user_id: str) -> tuple[int, int]:
    """返回用户 running 和 pending 任务数。调用方应持有 _task_lock。"""
    running = 0
    pending = 0
    for task_id, task in _task_store.items():
        refresh_stale_task_unlocked(task_id, task)
        if task.get("user_id") != user_id:
            continue
        if task.get("status") == "running":
            running += 1
        elif task.get("status") == "pending":
            pending += 1
    return running, pending


def get_queue_position(task_id: str) -> int | None:
    with _docgen_queue_lock:
        try:
            return _docgen_queued_task_ids.index(task_id) + 1
        except ValueError:
            return None


def get_docgen_queue_stats() -> dict:
    with _task_lock:
        running = sum(1 for task in _task_store.values() if task.get("status") == "running")
        pending = sum(1 for task in _task_store.values() if task.get("status") == "pending")
    with _docgen_queue_lock:
        queued = len(_docgen_queued_task_ids)
    return {
        "max_workers": DOC_GEN_MAX_WORKERS,
        "queue_limit": DOC_GEN_QUEUE_LIMIT,
        "per_user_limit": DOC_GEN_PER_USER_LIMIT,
        "per_user_queue_limit": DOC_GEN_PER_USER_QUEUE_LIMIT,
        "running": running,
        "pending": pending,
        "queued": queued,
        "queue_remaining": max(DOC_GEN_QUEUE_LIMIT - queued, 0),
    }


def try_reserve_user_running_slot(task_id: str, user_id: str | None) -> bool:
    if not user_id:
        return True
    with _task_lock:
        if task_id in _docgen_cancelled_task_ids or task_id not in _task_store:
            return False
        user_running, _ = count_user_active_tasks_unlocked(user_id)
        if user_running >= DOC_GEN_PER_USER_LIMIT:
            return False
        now_ts = datetime.now().timestamp()
        _task_store[task_id].update(
            {
                "status": "running",
                "progress": max(int(_task_store[task_id].get("progress") or 0), 1),
                "current_step": "任务出队，准备生成",
                "updated_timestamp": now_ts,
            }
        )
        persist_task_store_unlocked()
        return True


def refresh_stale_task_unlocked(task_id: str, task: dict) -> None:
    """将长时间无活动的 pending/running 任务自动标记为失败。调用方应持有 _task_lock。"""
    if task.get("status") not in {"pending", "running"}:
        return

    now_ts = datetime.now().timestamp()
    activity_ts = max(
        task.get("updated_timestamp") or 0,
        task.get("created_timestamp") or 0,
    )

    if task.get("status") == "pending":
        created_ts = task.get("created_timestamp") or activity_ts
        if created_ts and now_ts - created_ts <= PENDING_TASK_TIMEOUT_SECONDS:
            return
        task["status"] = "failed"
        task["error"] = f"生成任务排队超过 {PENDING_TASK_TIMEOUT_SECONDS} 秒，已自动取消"
        task["current_step"] = "排队超时"
        task["updated_timestamp"] = now_ts
        persist_task_store_unlocked()
        return

    log_file = get_task_log_file(task_id)
    if os.path.exists(log_file):
        try:
            activity_ts = max(activity_ts, os.path.getmtime(log_file))
        except OSError:
            pass

    if activity_ts and now_ts - activity_ts <= STALE_TASK_TIMEOUT_SECONDS:
        return

    task["status"] = "failed"
    task["error"] = f"生成任务长时间无输出，已自动停止（超过 {STALE_TASK_TIMEOUT_SECONDS} 秒无进展）"
    task["current_step"] = "任务已超时停止"
    task["updated_timestamp"] = now_ts
    persist_task_store_unlocked()


def ensure_docgen_workers_started() -> None:
    global _docgen_workers_started
    with _docgen_queue_lock:
        if _docgen_workers_started:
            return
        _docgen_workers_started = True
        for index in range(DOC_GEN_MAX_WORKERS):
            thread = threading.Thread(
                target=docgen_worker_loop,
                name=f"docgen-worker-{index + 1}",
                daemon=True,
            )
            thread.start()
        logger.info(
            "Doc generation worker pool started: max_workers=%s, queue_limit=%s, per_user_limit=%s, per_user_queue_limit=%s",
            DOC_GEN_MAX_WORKERS,
            DOC_GEN_QUEUE_LIMIT,
            DOC_GEN_PER_USER_LIMIT,
            DOC_GEN_PER_USER_QUEUE_LIMIT,
        )


def submit_generation_job(job: dict) -> tuple[bool, str]:
    ensure_docgen_workers_started()
    task_id = job["task_id"]
    with _docgen_queue_lock:
        if len(_docgen_queued_task_ids) >= DOC_GEN_QUEUE_LIMIT:
            return False, "文档生成队列已满，请稍后再试"
        _docgen_queued_task_ids.append(task_id)
        queue_position = len(_docgen_queued_task_ids)
    try:
        _docgen_queue.put_nowait(job)
    except queue.Full:
        with _docgen_queue_lock:
            if task_id in _docgen_queued_task_ids:
                _docgen_queued_task_ids.remove(task_id)
        return False, "文档生成队列已满，请稍后再试"

    update_task_status(
        task_id,
        status="pending",
        progress=0,
        queue_position=queue_position,
        current_step=f"排队中，前面还有 {max(queue_position - 1, 0)} 个任务",
    )
    return True, ""


def docgen_worker_loop() -> None:
    while True:
        job = _docgen_queue.get()
        task_id = job.get("task_id")
        try:
            user_id = job.get("user_id")
            if should_skip_docgen_job(task_id):
                remove_docgen_queued_task(task_id)
                continue

            if not try_reserve_user_running_slot(task_id, user_id):
                if should_skip_docgen_job(task_id):
                    remove_docgen_queued_task(task_id)
                    continue
                try:
                    _docgen_queue.put_nowait(job)
                except queue.Full:
                    update_task_status(task_id, status="failed", error="文档生成队列已满，任务无法重新排队", current_step="重新排队失败")
                else:
                    update_task_status(task_id, current_step=f"排队中：同一用户最多同时生成 {DOC_GEN_PER_USER_LIMIT} 个任务")
                    import time
                    time.sleep(1)
                continue

            with _docgen_queue_lock:
                if task_id in _docgen_queued_task_ids:
                    _docgen_queued_task_ids.remove(task_id)
            update_task_status(task_id, queue_position=None, current_step="任务出队，准备生成")
            run_generation(**job)
        except Exception as e:
            logger.exception("Doc generation worker error: %s", e)
            if task_id and not is_docgen_task_cancelled(task_id):
                update_task_status(task_id, status="failed", error=str(e)[:500], current_step="生成任务异常")
        finally:
            _docgen_queue.task_done()


# ============================================================
# 文档生成（后台线程调度 doc_gen_new/generate.py，再由它调用 12 个生成脚本）
# ============================================================

def run_generation(
    task_id: str,
    doc_type: str,
    topic: str,
    user_id: str,
    output_dir: str,
    log_file: str = None,
    llm_id: str = None,
    reference_file: str | None = None,
) -> None:
    """在后台线程中运行文档生成。"""
    
    if doc_type not in DOC_TYPES:
        update_task_status(task_id, status="failed", error=f"不支持的文档类型: {doc_type}")
        return
    if is_docgen_task_cancelled(task_id):
        return
    
    try:
        update_task_status(task_id, status="running", progress=5, current_step="启动生成任务...")
        logger.info(f"Starting generation: task_id={task_id}, doc_type={doc_type}, topic={topic}, user_id={user_id}, llm_id={llm_id}, reference_file={reference_file}")

        # 导入 DocumentGenerator（已在项目路径中）
        from doc_gen_new.generate import DocumentGenerationCancelled, DocumentGenerator

        def progress_callback(progress: int, message: str):
            """进度回调函数"""
            if is_docgen_task_cancelled(task_id):
                raise DocumentGenerationCancelled(f"任务已取消: {task_id}")
            update_task_status(task_id, progress=progress, current_step=message)
            logger.info(f"[{progress}%] {message}")
        
        # 创建生成器实例
        generator = DocumentGenerator(
            tenant_id=user_id,
            output_dir=output_dir,
            progress_callback=progress_callback,
            log_file=log_file,
            llm_id=llm_id,
            reference_file=reference_file,
            cancel_check=lambda: is_docgen_task_cancelled(task_id),
        )
        if not register_docgen_generator(task_id, generator):
            generator.cancel()
            return

        # 生成文档
        update_task_status(task_id, progress=10, current_step="开始生成...")
        result = generator.generate(doc_type, topic)
        if is_docgen_task_cancelled(task_id):
            return

        if result.get("success"):
            output_file = result.get("output_file")
            output_filename = result.get("filename", os.path.basename(output_file))
            file_size = os.path.getsize(output_file) if os.path.exists(output_file) else 0
            
            update_task_status(task_id,
                status="completed",
                progress=100,
                current_step="生成完成",
                output_file=output_file,
                output_filename=output_filename,
                file_size=file_size
            )
            logger.info(f"Generation completed: {output_file}")
        else:
            update_task_status(task_id,
                status="failed",
                error="生成失败"
            )

    except DocumentGenerationCancelled:
        logger.info("Document generation cancelled: task_id=%s", task_id)
    except Exception as e:
        logger.exception(f"Generation error: {e}")
        if not is_docgen_task_cancelled(task_id):
            update_task_status(task_id, status="failed", error=str(e)[:500])
    finally:
        unregister_docgen_generator(task_id)


MIME_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def get_soffice_bin() -> str:
    office_bin = shutil.which("soffice") or shutil.which("libreoffice")
    if not office_bin:
        raise RuntimeError("未找到 LibreOffice/soffice，无法生成预览 PDF")
    return office_bin


def get_preview_dir(task_id: str) -> Path:
    preview_dir = get_doc_gen_new_dir() / "output" / "preview" / task_id
    preview_dir.mkdir(parents=True, exist_ok=True)
    return preview_dir


def convert_to_pdf(input_file: str, task_id: str) -> Path:
    """将生成结果转成 PDF 供前端预览。"""
    input_path = Path(input_file)
    if input_path.suffix.lower() == ".pdf":
        return input_path
    preview_dir = get_preview_dir(task_id)
    pdf_path = preview_dir / f"{input_path.stem}.pdf"
    if pdf_path.exists() and pdf_path.stat().st_mtime >= input_path.stat().st_mtime:
        return pdf_path

    gotenberg_url = os.environ.get("GOTENBERG_URL", "").rstrip("/")
    if gotenberg_url:
        with input_path.open("rb") as f:
            resp = requests.post(
                f"{gotenberg_url}/forms/libreoffice/convert",
                files={"files": (input_path.name, f.read())},
                timeout=get_gotenberg_request_timeout(),
            )
        if resp.status_code == 200:
            pdf_path.write_bytes(resp.content)
            return pdf_path
        logger.warning(
            "Gotenberg conversion failed for %s preview: HTTP %s %s. Falling back to local soffice.",
            input_path.suffix.lower(),
            resp.status_code,
            resp.text[:200],
        )

    office_home = preview_dir / "office-home"
    office_runtime = preview_dir / "office-runtime"
    office_profile = preview_dir / "office-profile"
    office_home.mkdir(parents=True, exist_ok=True)
    office_runtime.mkdir(parents=True, exist_ok=True)
    office_profile.mkdir(parents=True, exist_ok=True)
    os.chmod(office_runtime, 0o700)

    cmd = [
        get_soffice_bin(),
        f"-env:UserInstallation={office_profile.as_uri()}",
        "--headless",
        "--nologo",
        "--nofirststartwizard",
        "--nolockcheck",
        "--convert-to",
        "pdf",
        "--outdir",
        str(preview_dir),
        str(input_path),
    ]
    env = os.environ.copy()
    env["HOME"] = str(office_home)
    env["XDG_RUNTIME_DIR"] = str(office_runtime)
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout or "LibreOffice 转 PDF 失败")
    if not pdf_path.exists():
        raise RuntimeError("PDF 转换完成，但未找到输出文件")
    return pdf_path


def get_owned_task(task_id: str) -> dict:
    task = get_task_status(task_id)
    if not task:
        raise ValueError("任务不存在")
    if task.get("user_id") != current_user.id:
        raise PermissionError("无权访问该任务")
    return task


def build_content_disposition(filename: str, as_attachment: bool = True) -> str:
    """构建兼容中文文件名的 Content-Disposition。"""
    disposition = "attachment" if as_attachment else "inline"
    safe_filename = filename.replace("\\", "_").replace('"', "_")
    ascii_filename = safe_filename.encode("ascii", "ignore").decode("ascii").strip()
    if not ascii_filename:
        ascii_filename = f"document{Path(safe_filename).suffix}"
    encoded_filename = quote(safe_filename, safe="")
    return (
        f'{disposition}; filename="{ascii_filename}"; '
        f"filename*=UTF-8''{encoded_filename}"
    )


# ============================================================
# API 路由
# ============================================================

@manager.route("/types", methods=["GET"])
@login_required
def get_doc_types():
    """获取文档类型列表"""
    try:
        types = [
            {
                "id": doc_id,
                "name": info["name"],
                "description": info["description"],
                "output_ext": info["output_ext"],
            }
            for doc_id, info in DOC_TYPES.items()
        ]
        return get_json_result(data=types)
    except Exception as e:
        return server_error_response(e)


@manager.route("/generate", methods=["POST"])
@login_required
async def generate_document():
    """生成文档"""
    try:
        uploaded_files = []
        if (request.content_type or "").lower().startswith("multipart/form-data"):
            form = await request.form
            files = await request.files
            req = form.to_dict()
            uploaded_files = files.getlist("reference_files")
            if "llm_config" in req and isinstance(req["llm_config"], str):
                try:
                    req["llm_config"] = json.loads(req["llm_config"])
                except Exception:
                    req["llm_config"] = {}
        else:
            req = await request.json

        topic = req.get("topic", "").strip()
        doc_type = req.get("doc_type", "")
        reference_examples = parse_reference_examples(req.get("reference_examples"))
        llm_config = req.get("llm_config", {})
        llm_id = llm_config.get("llm_id") if llm_config else None

        if not topic:
            return get_data_error_result(message="主题不能为空")
        if not doc_type:
            return get_data_error_result(message="文档类型不能为空")
        if doc_type not in DOC_TYPES:
            return get_data_error_result(message=f"不支持的文档类型: {doc_type}")

        user_id = current_user.id
        with _task_lock:
            user_running, user_pending = count_user_active_tasks_unlocked(user_id)
        if user_running + user_pending >= DOC_GEN_PER_USER_QUEUE_LIMIT:
            return get_data_error_result(
                message=(
                    f"你的文档生成任务过多，请等待已有任务完成后再提交。"
                    f"当前运行 {user_running} 个，排队 {user_pending} 个，"
                    f"单用户最多允许 {DOC_GEN_PER_USER_QUEUE_LIMIT} 个待处理任务。"
                )
            )

        stats = get_docgen_queue_stats()
        if stats["queued"] >= DOC_GEN_QUEUE_LIMIT:
            return get_data_error_result(
                message=f"文档生成队列已满，请稍后再试。当前队列上限 {DOC_GEN_QUEUE_LIMIT}。"
            )

        task_id = str(uuid.uuid4())
        output_dir = str(get_user_output_dir(user_id))
        try:
            reference_file, reference_names = build_reference_file(
                task_id,
                uploaded_files=uploaded_files,
                example_keys=reference_examples,
            )
        except Exception as e:
            return get_data_error_result(message=str(e))

        update_task_status(task_id,
            user_id=user_id,
            doc_type=doc_type,
            topic=topic,
            reference_file=reference_file,
            reference_names=reference_names,
            llm_id=llm_id,
            status="pending",
            progress=0,
            current_step="创建任务，等待入队",
            created_timestamp=datetime.now().timestamp(),
        )

        log_file = get_task_log_file(task_id)
        queued, error = submit_generation_job(
            {
                "task_id": task_id,
                "doc_type": doc_type,
                "topic": topic,
                "user_id": user_id,
                "output_dir": output_dir,
                "log_file": log_file,
                "llm_id": llm_id,
                "reference_file": reference_file,
            }
        )
        if not queued:
            update_task_status(task_id, status="failed", error=error, current_step="入队失败")
            return get_data_error_result(message=error)

        queue_position = get_queue_position(task_id)
        return get_json_result(data={
            "task_id": task_id,
            "status": "pending",
            "queue_position": queue_position,
            "queue": get_docgen_queue_stats(),
            "message": "文档生成任务已提交，正在排队"
        })

    except Exception as e:
        logger.exception("Error in generate_document")
        return server_error_response(e)


@manager.route("/task/<task_id>", methods=["GET"])
@login_required
def get_task(task_id: str):
    """获取任务状态"""
    try:
        task = get_task_status(task_id)

        if not task:
            return get_data_error_result(message="任务不存在")
        if task.get("user_id") != current_user.id:
            return get_data_error_result(message="无权访问该任务")

        status = task.get("status", "unknown")
        response_data = {
            "task_id": task_id,
            "status": status,
            "progress": task.get("progress", 0),
            "current_step": task.get("current_step", ""),
            "queue_position": get_queue_position(task_id) if status == "pending" else task.get("queue_position"),
            "queue": get_docgen_queue_stats(),
        }

        if status == "completed":
            response_data["output_file"] = task.get("output_file", "")
            response_data["output_filename"] = task.get("output_filename", "")
            response_data["file_size"] = task.get("file_size", 0)
        elif status == "failed":
            response_data["error"] = task.get("error", "未知错误")

        return get_json_result(data=response_data)

    except Exception as e:
        return server_error_response(e)


@manager.route("/tasks", methods=["GET"])
@login_required
def list_tasks():
    """获取任务列表"""
    try:
        user_id = current_user.id
        tasks = get_user_tasks(user_id)

        result = []
        for task in tasks:
            status = task.get("status", "unknown")
            item = {
                "id": task["task_id"],
                "task_id": task["task_id"],
                "doc_type": task.get("doc_type", ""),
                "topic": task.get("topic", ""),
                "status": status,
                "progress": task.get("progress", 0),
                "current_step": task.get("current_step", ""),
                "queue_position": get_queue_position(task["task_id"]) if status == "pending" else task.get("queue_position"),
                "created_at": datetime.fromtimestamp(
                    task.get("created_timestamp", datetime.now().timestamp())
                ).isoformat() if task.get("created_timestamp") else None,
            }

            if status == "completed":
                item["output_file"] = task.get("output_file", "")
                item["output_filename"] = task.get("output_filename", "")
                item["file_size"] = task.get("file_size", 0)
            elif status == "failed":
                item["error"] = task.get("error", "")

            result.append(item)

        result.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return get_json_result(data=result)

    except Exception as e:
        return server_error_response(e)


@manager.route("/queue", methods=["GET"])
@login_required
def get_queue_status():
    """获取文档生成队列状态。"""
    try:
        return get_json_result(data=get_docgen_queue_stats())
    except Exception as e:
        return server_error_response(e)


@manager.route("/download/<task_id>", methods=["GET"])
@login_required
async def download_document(task_id: str):
    """下载文档"""
    try:
        task = get_task_status(task_id)

        if not task:
            return get_data_error_result(message="任务不存在")

        if task.get("user_id") != current_user.id:
            return get_data_error_result(message="无权访问该任务")

        output_file = task.get("output_file")
        if not output_file or not os.path.exists(output_file):
            return get_data_error_result(message="文件不存在或尚未生成")

        output_filename = task.get("output_filename", os.path.basename(output_file))

        ext = os.path.splitext(output_file)[1].lower()
        mimetype = MIME_TYPES.get(ext, "application/octet-stream")

        response = await send_file(
            output_file,
            mimetype=mimetype,
            as_attachment=True,
            attachment_filename=output_filename,
        )
        response.headers["Content-Disposition"] = build_content_disposition(
            output_filename,
            as_attachment=True,
        )
        return response

    except Exception as e:
        logger.exception(f"Download error: {e}")
        return server_error_response(e)


@manager.route("/preview_file/<task_id>", methods=["GET"])
@login_required
async def preview_file(task_id: str):
    """以 PDF 文件形式预览生成文档，支持 docx/pptx/xlsx。"""
    try:
        task = get_task_status(task_id)

        if not task:
            return get_data_error_result(message="任务不存在")

        if task.get("user_id") != current_user.id:
            return get_data_error_result(message="无权访问该任务")

        if task.get("status") != "completed":
            return get_data_error_result(message="文档尚未生成完成")

        output_file = task.get("output_file")
        if not output_file or not os.path.exists(output_file):
            return get_data_error_result(message="文件不存在")

        pdf_path = convert_to_pdf(output_file, task_id)
        response = await send_file(
            str(pdf_path),
            mimetype="application/pdf",
            as_attachment=False,
            attachment_filename=pdf_path.name,
        )
        response.headers["Content-Disposition"] = build_content_disposition(
            pdf_path.name,
            as_attachment=False,
        )
        return response

    except Exception as e:
        logger.exception(f"Preview file error: {e}")
        return server_error_response(e)


@manager.route("/logs/<task_id>", methods=["GET"])
@login_required
async def stream_logs(task_id: str):
    """
    SSE 日志流
    前端通过 EventSource 连接到 /doc-gen/logs/{task_id} 获取实时日志
    """
    task = get_task_status(task_id)
    if not task:
        return get_data_error_result(message="任务不存在")
    if task.get("user_id") != current_user.id:
        return get_data_error_result(message="无权访问该任务")

    log_file = get_task_log_file(task_id)
    requested_offset = request.args.get("offset", default=0, type=int) or 0
    
    async def generate():
        """生成 SSE 流"""
        try:
            # 发送初始连接成功消息
            yield f"data: {json.dumps({'type': 'connected', 'message': '日志流已连接'})}\n\n"
            
            last_position = max(0, requested_offset)
            check_count = 0
            max_checks = 7200  # 最多检查 1 小时（每 500ms 一次）
            
            while check_count < max_checks:
                check_count += 1

                # 先读取新增日志，避免任务结束后最后几行 print 丢失
                if os.path.exists(log_file):
                    with open(log_file, 'r', encoding='utf-8') as f:
                        try:
                            f.seek(last_position)
                        except (OSError, ValueError):
                            last_position = 0
                            f.seek(last_position)
                        while True:
                            line = f.readline()
                            if not line:
                                break
                            last_position = f.tell()
                            if line.strip():
                                yield f"data: {json.dumps({'type': 'log', 'content': line.rstrip(), 'position': last_position})}\n\n"

                # 再检查任务状态，并发送当前进度
                current_task = get_task_status(task_id)
                if not current_task or is_docgen_task_cancelled(task_id):
                    yield f"data: {json.dumps({'type': 'status', 'status': 'deleted', 'progress': 0})}\n\n"
                    break
                status = current_task.get("status", "unknown")
                
                yield f"data: {json.dumps({'type': 'progress', 'progress': current_task.get('progress', 0), 'step': current_task.get('current_step', '')})}\n\n"

                if status in ["completed", "failed"]:
                    yield f"data: {json.dumps({'type': 'status', 'status': status, 'progress': current_task.get('progress', 0)})}\n\n"
                    break
                
                # 每 500ms 检查一次，降低空转开销
                import asyncio
                await asyncio.sleep(0.5)
            
            # 发送结束信号
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            
        except Exception as e:
            logger.exception(f"SSE log stream error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    from quart import Response
    return Response(
        generate(),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no',
        }
    )


@manager.route("/preview/<task_id>", methods=["GET"])
@login_required
def preview_document(task_id: str):
    """预览文档"""
    try:
        task = get_task_status(task_id)

        if not task:
            return get_data_error_result(message="任务不存在")

        if task.get("user_id") != current_user.id:
            return get_data_error_result(message="无权访问该任务")

        output_file = task.get("output_file")
        if not output_file or not os.path.exists(output_file):
            return get_data_error_result(message="文件不存在")

        content = ""
        ext = os.path.splitext(output_file)[1].lower()

        if ext == ".docx":
            from docx import Document
            doc = Document(output_file)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            table_lines = []
            for table in doc.tables:
                for row in table.rows:
                    values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if values:
                        table_lines.append(" | ".join(values))
            content = "\n\n".join(paragraphs + table_lines)
        elif ext == ".pptx":
            from pptx import Presentation
            prs = Presentation(output_file)
            slides = []
            for index, slide in enumerate(prs.slides, start=1):
                texts = []
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False) and shape.text.strip():
                        texts.append(shape.text.strip())
                    elif getattr(shape, "has_table", False):
                        for row in shape.table.rows:
                            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                            if values:
                                texts.append(" | ".join(values))
                if texts:
                    slides.append(f"第 {index} 页\n" + "\n".join(texts))
            content = "\n\n".join(slides)
        elif ext == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(output_file, data_only=True, read_only=True)
            sheets = []
            for ws in wb.worksheets:
                rows = []
                for row in ws.iter_rows(values_only=True):
                    values = [str(value) for value in row if value not in (None, "")]
                    if values:
                        rows.append(" | ".join(values))
                    if len(rows) >= 120:
                        break
                if rows:
                    sheets.append(f"【{ws.title}】\n" + "\n".join(rows))
            content = "\n\n".join(sheets)

        preview = content[:5000] if len(content) > 5000 else content

        return get_json_result(data={
            "filename": task.get("output_filename", "未知"),
            "preview": preview,
            "full_length": len(content)
        })

    except Exception as e:
        logger.exception(f"Preview error: {e}")
        return server_error_response(e)


@manager.route("/delete/<task_id>", methods=["DELETE"])
@login_required
def delete_task(task_id: str):
    """删除任务"""
    try:
        task = get_task_status(task_id)

        if not task:
            return get_data_error_result(message="任务不存在")

        if task.get("user_id") != current_user.id:
            return get_data_error_result(message="无权访问该任务")

        cancel_docgen_task(task_id)

        output_file = task.get("output_file")
        if output_file and os.path.exists(output_file):
            os.remove(output_file)

        with _task_lock:
            if task_id in _task_store:
                del _task_store[task_id]
                persist_task_store_unlocked()

        return get_json_result(data={"message": "任务已取消并删除"})

    except Exception as e:
        logger.exception(f"Delete error: {e}")
        return server_error_response(e)


# 兼容性路由
@manager.route("/list", methods=["GET"])
@login_required
def list_documents():
    return list_tasks()
