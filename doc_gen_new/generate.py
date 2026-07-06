#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文档生成核心模块
统一调度 doc_gen_new 下的 12 个文档生成脚本
支持实时日志输出
"""

import os
import sys
import json
import logging
import re
import signal
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Callable
from urllib.parse import urlparse
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

# 添加项目路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)


class DocumentGenerationCancelled(RuntimeError):
    """Raised when a document generation task is cancelled by the user."""


DOC_SCRIPT_CONFIG = {
    "a1": {
        "script": Path(__file__).resolve().parent / "a1" / "a1.py",
        "output_ext": ".docx",
    },
    "a2-1": {
        "script": Path(__file__).resolve().parent / "a2-1" / "a2-1.py",
        "output_ext": ".pptx",
    },
    "a2-2": {
        "script": Path(__file__).resolve().parent / "a2-2" / "a2-2.py",
        "output_ext": ".pptx",
    },
    "a2-3": {
        "script": Path(__file__).resolve().parent / "a2-3" / "a2-3.py",
        "output_ext": ".docx",
    },
    "a3": {
        "script": Path(__file__).resolve().parent / "a3" / "a3.py",
        "output_ext": ".xlsx",
    },
    "a4": {
        "script": Path(__file__).resolve().parent / "a4" / "a4.py",
        "output_ext": ".docx",
    },
    "a5": {
        "script": Path(__file__).resolve().parent / "a5" / "a5.py",
        "output_ext": ".xlsx",
    },
    "e2": {
        "script": Path(__file__).resolve().parent / "e2" / "e2.py",
        "output_ext": ".docx",
    },
    "e3": {
        "script": Path(__file__).resolve().parent / "e3" / "e3.py",
        "output_ext": ".docx",
    },
    "e5": {
        "script": Path(__file__).resolve().parent / "e5" / "e5.py",
        "output_ext": ".docx",
    },
    "e9-1": {
        "script": Path(__file__).resolve().parent / "e9-1" / "e9-1.py",
        "output_ext": ".docx",
    },
    "e9-2": {
        "script": Path(__file__).resolve().parent / "e9-2" / "e9-2.py",
        "output_ext": ".pptx",
    },
}


class LogFileHandler(logging.Handler):
    """自定义日志处理器 - 输出到文件"""
    
    def __init__(self, log_file: str):
        super().__init__()
        self.log_file = log_file
        self.file_lock = threading.Lock()
        
    def emit(self, record):
        if not self.log_file:
            return
        try:
            msg = self.format(record) + "\n"
            with self.file_lock:
                with open(self.log_file, 'a', encoding='utf-8') as f:
                    f.write(msg)
        except Exception:
            self.handleError(record)


def get_generator_python() -> str:
    """获取 Python 解释器路径"""
    script_dir = Path(__file__).resolve().parent.parent
    venv_python = script_dir / ".venv" / "bin" / "python"
    if venv_python.exists():
        return str(venv_python)
    return sys.executable


def remove_invalid_proxy_env(env: dict[str, str]) -> None:
    """移除格式非法的代理变量，避免 httpx/litellm 在 import 阶段失败。"""
    for key in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"]:
        value = env.get(key)
        if not value:
            continue
        try:
            _ = urlparse(value).port
        except ValueError:
            logger.warning("Ignoring invalid proxy env %s=%s", key, value)
            env.pop(key, None)


class DocumentGenerator:
    """
    文档生成器类
    
    使用示例:
        generator = DocumentGenerator(
            tenant_id="user_id",
            output_dir="/path/to/output",
        )
        
        result = generator.generate("a1", "纯电动重卡开发建议书")
    """
    
    def __init__(
        self,
        tenant_id: str,
        output_dir: str,
        progress_callback: Optional[Callable[[int, str], None]] = None,
        log_file: Optional[str] = None,
        llm_id: Optional[str] = None,
        reference_file: Optional[str] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ):
        """
        初始化文档生成器

        Args:
            tenant_id: 租户ID
            output_dir: 输出目录
            progress_callback: 进度回调函数
            log_file: 日志文件路径（用于实时日志流）
            llm_id: 模型ID（格式: llm_name@factory），不传则使用默认模型
            reference_file: 外部参考资料抽取后的纯文本文件路径
            cancel_check: 返回 True 时中止当前生成任务
        """
        self.tenant_id = tenant_id
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.progress_callback = progress_callback or (lambda p, m: logger.info(f"[{p}%] {m}"))
        self.llm_id = llm_id
        self.reference_file = reference_file
        self.cancel_check = cancel_check
        self._cancelled = False
        self._current_proc: Optional[subprocess.Popen] = None
        self._proc_lock = threading.Lock()

        # 添加日志文件处理器
        if log_file:
            log_handler = LogFileHandler(log_file)
            log_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
            logger.addHandler(log_handler)
            self._log_handler = log_handler
            logger.info(f"日志将输出到: {log_file}")
        else:
            self._log_handler = None
        
        # 文档类型配置
        self.doc_types = {
            "a1": {
                "name": "产品开发建议书",
                "sections": ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9"]
            },
            "a2-1": {
                "name": "市场调研报告", 
                "sections": ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10", "P11"]
            },
            "a2-2": {
                "name": "整车技术路线与初步方案",
                "sections": []
            },
            "a2-3": {
                "name": "项目策划书",
                "sections": []
            },
            "a3": {
                "name": "初版质量目标",
                "sections": []
            },
            "a4": {
                "name": "设计任务联系单",
                "sections": []
            },
            "a5": {
                "name": "整车性能目标（VTS）冻结",
                "sections": []
            },
            "e2": {
                "name": "工艺同步开发工艺方案报告",
                "sections": []
            },
            "e3": {
                "name": "试验任务书",
                "sections": []
            },
            "e5": {
                "name": "生产准备门工作总结",
                "sections": []
            },
            "e9-1": {
                "name": "项目预算执行报告",
                "sections": []
            },
            "e9-2": {
                "name": "商业化成功评价",
                "sections": []
            }
        }

    def _close_log_handler(self):
        """移除本次任务的日志处理器，避免后续任务串写到旧日志文件。"""
        handler = getattr(self, "_log_handler", None)
        if handler:
            logger.removeHandler(handler)
            handler.close()
            self._log_handler = None

    def _is_cancelled(self) -> bool:
        if self._cancelled:
            return True
        if self.cancel_check:
            try:
                return bool(self.cancel_check())
            except Exception as e:
                logger.warning("Cancel check failed: %s", e)
        return False

    def _check_cancelled(self):
        if self._is_cancelled():
            raise DocumentGenerationCancelled("文档生成任务已取消")

    def cancel(self):
        """取消当前任务，并终止本任务启动的子进程。"""
        self._cancelled = True
        with self._proc_lock:
            proc = self._current_proc
        self._terminate_process(proc)
        if proc is None:
            self._close_log_handler()

    def _terminate_process(self, proc: Optional[subprocess.Popen]) -> None:
        if not proc or proc.poll() is not None:
            return
        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, signal.SIGTERM)
            else:
                proc.terminate()
        except ProcessLookupError:
            return
        except Exception as e:
            logger.warning("Failed to terminate document script process %s: %s", proc.pid, e)
            try:
                proc.terminate()
            except Exception:
                pass

        try:
            proc.wait(timeout=3)
            return
        except subprocess.TimeoutExpired:
            pass
        except Exception:
            return

        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except ProcessLookupError:
            return
        except Exception as e:
            logger.warning("Failed to kill document script process %s: %s", proc.pid, e)
    
    def _report_progress(self, progress: int, message: str):
        """报告进度"""
        self._check_cancelled()
        logger.info(f"[{progress}%] {message}")
        self.progress_callback(progress, message)
        self._check_cancelled()
    
    def _load_knowledge(self, doc_type: str) -> str:
        """加载知识库"""
        doc_gen_dir = Path(__file__).resolve().parent
        knowledge_file = doc_gen_dir / doc_type / f"{doc_type}-knowledge.md"
        
        if knowledge_file.exists():
            with open(knowledge_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        return ""
    
    def _generate_with_model_api(self, prompt: str, temperature: float = 0.7, 
                                  max_tokens: int = 4096, system_prompt: str = None) -> str:
        """
        使用 LLMBundle 直接调用模型（与聊天页面一致）
        """
        try:
            from api.db.services.llm_service import LLMBundle
            from common.constants import LLMType

            logger.info(f"Creating LLMBundle for tenant: {self.tenant_id}")
            
            # LLMBundle 支持 llm_name@factory，直接传完整 llm_id 才能准确选中供应商。
            llm_name = self.llm_id or None
            if llm_name:
                logger.info(f"Using specified model: {llm_name}")
            
            chat_mdl = LLMBundle(self.tenant_id, LLMType.CHAT, llm_name=llm_name)
            logger.info(f"LLMBundle created, model type: {type(chat_mdl.mdl)}")
            
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            
            logger.info(f"Calling LLM via LLMBundle for tenant: {self.tenant_id}")
            
            full_response = ""
            gen_conf = {"temperature": temperature, "max_tokens": max_tokens}
            logger.info(f"Calling chat_streamly with gen_conf: {gen_conf}")
            
            response_generator = chat_mdl.chat_streamly("", messages, gen_conf)
            logger.info(f"Got response generator: {type(response_generator)}")
            
            if response_generator is None:
                raise RuntimeError("chat_streamly returned None")
            
            for response in response_generator:
                if response is not None:
                    full_response = response
            
            logger.info(f"Got response, length: {len(full_response)}")
            return full_response
            
        except Exception as e:
            logger.error(f"LLMBundle call failed: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise RuntimeError(f"模型调用失败: {str(e)}")
    
    def _call_llm_json(self, prompt: str) -> dict:
        """调用 LLM 并解析 JSON"""
        content = self._generate_with_model_api(prompt)
        
        # 清理可能的代码块
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()
        
        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}, content: {content[:200]}")
            # 返回默认结构
            return {}
    
    def generate(self, doc_type: str, topic: str, **kwargs) -> Dict[str, Any]:
        """
        生成文档
        """
        self._check_cancelled()
        if doc_type not in self.doc_types:
            raise ValueError(f"不支持的文档类型: {doc_type}")
        
        config = self.doc_types[doc_type]
        self._report_progress(0, f"开始生成 {config['name']}...")
        
        try:
            return self._generate_with_script(doc_type, topic)
        except DocumentGenerationCancelled:
            logger.info("Document generation cancelled")
            raise
        except Exception as e:
            logger.exception(f"Document generation failed: {e}")
            raise
        finally:
            self._close_log_handler()

    def _progress_from_script_line(self, doc_type: str, line: str) -> Optional[tuple[int, str]]:
        """从脚本 stdout 中提取粗粒度进度。"""
        if "开始生成全文规划" in line or "outline" in line.lower():
            return 10, "生成全文规划..."
        if "标题生成完成" in line or "报告标题生成完成" in line or "项目标题生成完成" in line:
            return 18, "生成标题完成"
        if "开始逐段生成" in line or "开始逐页生成" in line:
            return 22, "开始生成正文..."
        if "开始回填" in line or "正在打开" in line:
            return 82, "正在回填模板..."
        if "开始生成关键指标表" in line or "开始生成质量指标表" in line or "开始生成风险表格" in line:
            return 88, "正在生成表格..."
        if "输出文件" in line or "已保存" in line:
            return 98, "正在保存文件..."

        match = re.search(r"正在生成\s+([Pp])(\d+)", line)
        if not match:
            return None

        section = int(match.group(2))
        totals = {
            "a1": 9,
            "a2-1": 11,
            "a2-2": 23,
            "a2-3": 22,
            "a3": 6,
            "a4": 6,
            "a5": 6,
            "e2": 4,
            "e3": 6,
            "e5": 20,
            "e9-1": 6,
            "e9-2": 6,
        }
        total = totals.get(doc_type, 10)
        progress = 22 + int(55 * min(section, total) / total)
        return progress, f"正在生成 {match.group(1)}{section}..."

    def _extract_output_file(self, lines: list[str], output_ext: str, base_dir: Path) -> Optional[Path]:
        """从脚本输出中提取最终文件路径。"""
        marker_re = re.compile(r"(?:输出文件|文档已保存为|PPT已保存为|Excel文件已保存|文件已生成|文档已保存|已保存至|最终文件路径|最终文件保存为)\s*[：:]\s*(.+)")
        for line in reversed(lines):
            match = marker_re.search(line)
            if not match:
                continue
            candidate = match.group(1).strip().strip('"').strip("'")
            path = Path(candidate)
            if not path.is_absolute():
                path = (base_dir / path).resolve()
            if path.exists():
                return path
        candidates = list(self.output_dir.glob(f"*{output_ext}"))
        if not candidates:
            return None
        return max(candidates, key=lambda item: item.stat().st_mtime)

    def _generate_with_script(self, doc_type: str, topic: str) -> Dict[str, Any]:
        """调用 doc_gen_new 下对应的文档生成脚本。"""
        self._check_cancelled()
        script_config = DOC_SCRIPT_CONFIG.get(doc_type)
        if not script_config:
            raise ValueError(f"不支持的文档类型: {doc_type}")

        script_path = script_config["script"]
        output_ext = script_config["output_ext"]
        if not script_path.exists():
            raise FileNotFoundError(f"脚本未找到: {script_path}")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        remove_invalid_proxy_env(env)
        env["DOC_GEN_TOPIC"] = topic
        env["DOC_GEN_OUTPUT"] = str(self.output_dir)
        env["DOC_GEN_TENANT_ID"] = self.tenant_id
        if self.reference_file:
            env["DOC_GEN_REFERENCE_FILE"] = self.reference_file
            env["DOC_GEN_REFERENCE_FILES"] = self.reference_file
        env["PYTHONUNBUFFERED"] = "1"
        env.setdefault("LM_TIMEOUT_SECONDS", os.environ.get("DOC_GEN_LM_TIMEOUT_SECONDS", "180"))
        if self.llm_id:
            env["DOC_GEN_LLM_ID"] = self.llm_id
        script_timeout_seconds = int(os.environ.get("DOC_GEN_SCRIPT_TIMEOUT_SECONDS", "1800"))

        env.setdefault("DOC_GEN_TEMPERATURE", "0.1")
        env.setdefault("DOC_GEN_TOP_P", "0.3")
        env.setdefault("DOC_GEN_MAX_TOKENS", "4096")

        cmd = [get_generator_python(), "-u", str(script_path)]

        self._report_progress(5, f"启动 {script_path.name}...")
        logger.info("Running document script: %s", " ".join(cmd))

        lines: list[str] = []
        lines_lock = threading.Lock()
        popen_kwargs = {}
        if hasattr(os, "setsid"):
            popen_kwargs["start_new_session"] = True
        proc = subprocess.Popen(
            cmd,
            cwd=str(script_path.parent),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            **popen_kwargs,
        )
        with self._proc_lock:
            self._current_proc = proc

        if proc.stdin:
            try:
                self._check_cancelled()
                proc.stdin.write(f"{topic}\n")
                proc.stdin.flush()
            except BrokenPipeError:
                pass
            finally:
                proc.stdin.close()

        def stream_output() -> None:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if self._is_cancelled():
                    break
                line = raw_line.rstrip()
                if not line:
                    continue
                with lines_lock:
                    lines.append(line)
                logger.info(line)
                progress = self._progress_from_script_line(doc_type, line)
                if progress:
                    try:
                        self._report_progress(*progress)
                    except DocumentGenerationCancelled:
                        break

        reader = threading.Thread(target=stream_output, daemon=True)
        reader.start()

        return_code = None
        started_at = time.monotonic()
        try:
            while True:
                return_code = proc.poll()
                if return_code is not None:
                    break
                if self._is_cancelled():
                    self._terminate_process(proc)
                    raise DocumentGenerationCancelled("文档生成任务已取消")
                if time.monotonic() - started_at > script_timeout_seconds:
                    self._terminate_process(proc)
                    reader.join(timeout=2)
                    with lines_lock:
                        tail = "\n".join(lines[-20:])
                    raise RuntimeError(
                        f"{script_path.name} 执行超时（>{script_timeout_seconds}s）\n{tail}"
                    )
                time.sleep(0.5)
        except subprocess.TimeoutExpired:
            self._terminate_process(proc)
            reader.join(timeout=2)
            with lines_lock:
                tail = "\n".join(lines[-20:])
            raise RuntimeError(
                f"{script_path.name} 执行超时（>{script_timeout_seconds}s）\n{tail}"
            )
        finally:
            with self._proc_lock:
                if self._current_proc is proc:
                    self._current_proc = None

        reader.join(timeout=2)
        self._check_cancelled()
        if return_code != 0:
            with lines_lock:
                tail = "\n".join(lines[-20:])
            raise RuntimeError(f"{script_path.name} 执行失败，退出码 {return_code}\n{tail}")

        with lines_lock:
            output_file = self._extract_output_file(lines, output_ext, script_path.parent)
        if not output_file or not output_file.exists():
            raise RuntimeError("生成完成但未找到输出文件")

        self._report_progress(100, "生成完成")
        return {
            "success": True,
            "output_file": str(output_file),
            "filename": output_file.name,
            "topic": topic,
            "doc_type": doc_type,
        }
    
    def _generate_a1(self, topic: str) -> Dict[str, Any]:
        """生成产品开发建议书"""
        self._report_progress(5, "读取知识库...")
        knowledge = self._load_knowledge("a1")
        
        self._report_progress(10, "生成全文规划...")
        outline = self._generate_outline(topic, knowledge)
        
        self._report_progress(20, "生成文档标题...")
        title = self._generate_title(topic, outline)
        
        self._report_progress(25, "开始逐段生成...")
        sections = {}
        total = 9
        
        for i in range(1, total + 1):
            key = f"P{i}"
            progress = 25 + int(50 * i / total)
            self._report_progress(progress, f"生成 {key}...")
            sections[key] = self._generate_section_a1(key, topic, outline, knowledge, sections)
        
        self._report_progress(80, "生成表格...")
        metric_table = self._generate_metric_table(sections.get("P5", ""), outline)
        sales_table = self._generate_sales_table(sections.get("P7", ""), outline)
        
        self._report_progress(85, "填充模板...")
        output_file = self._fill_template_a1(topic, title, sections, metric_table, sales_table)
        
        self._report_progress(100, "生成完成")
        
        return {
            "success": True,
            "output_file": str(output_file),
            "filename": output_file.name,
            "topic": topic,
            "doc_type": "a1"
        }
    
    def _generate_outline(self, topic: str, knowledge: str) -> dict:
        """生成大纲"""
        prompt = f"""请为以下产品开发建议书生成写作规划。

【主题】
{topic}

【知识库】
{knowledge}

输出 JSON，只包含以下字段：
- topic_summary: 一句话概括
- market_background: 市场背景
- target_market: 目标市场
- customer_focus: 客户关注点
- product_plan: 产品规划
- development_goal: 开发目标
- competition_analysis: 竞争分析
- sales_forecast: 销量预测
"""
        try:
            return self._call_llm_json(prompt)
        except Exception as e:
            logger.warning(f"Outline generation failed: {e}")
            return {
                "topic_summary": topic,
                "market_background": "",
                "target_market": "",
                "customer_focus": "",
                "product_plan": "",
                "development_goal": "",
                "competition_analysis": "",
                "sales_forecast": ""
            }
    
    def _generate_title(self, topic: str, outline: dict) -> str:
        """生成标题"""
        prompt = f"""为以下产品开发建议书生成标题。

【主题】
{topic}

要求：格式为"XXX产品开发建议书"，不超过20字，只输出标题。
"""
        try:
            return self._generate_with_model_api(prompt).strip()
        except Exception as e:
            logger.warning(f"Title generation failed: {e}")
            return f"{topic}产品开发建议书"
    
    def _generate_section_a1(self, section_key: str, topic: str, outline: dict, 
                             knowledge: str, previous: dict) -> str:
        """生成章节内容"""
        section_map = {
            "P1": "背景与现状分析",
            "P2": "目标市场定位",
            "P3": "客户核心关注点",
            "P4": "产品规划",
            "P5": "开发目标及关键指标",
            "P6": "产品竞争力分析",
            "P7": "销量规划",
            "P8": "终端售价分析",
            "P9": "上市时间SOP"
        }
        
        prev_text = "\n\n".join([f"{k}：{v[:200]}..." for k, v in previous.items()]) if previous else "无"
        
        prompt = f"""你是一个资深产品规划经理，正在撰写《产品开发建议书》。

【主题】
{topic}

【知识库】
{knowledge}

【规划】
{json.dumps(outline, ensure_ascii=False)}

【已完成章节】
{prev_text}

【当前章节】
{section_key} - {section_map.get(section_key, section_key)}

输出要求：只输出正文，400字以上，专业客观。
"""
        try:
            return self._generate_with_model_api(prompt).strip()
        except Exception as e:
            logger.warning(f"Section {section_key} generation failed: {e}")
            return f"（待生成：{section_map.get(section_key, section_key)}）"
    
    def _generate_metric_table(self, p5_text: str, outline: dict) -> dict:
        """生成关键指标表"""
        prompt = f"""根据以下内容生成关键指标表。

【P5内容】
{p5_text}

输出 JSON，3行指标：
- A1, B1, C1: 第1行（关注项、项目、指标）
- A2, B2, C2: 第2行
- A3, B3, C3: 第3行
"""
        try:
            result = self._call_llm_json(prompt)
            # 确保有默认数据
            for key in ["A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"]:
                if key not in result:
                    result[key] = "-"
            return result
        except Exception as e:
            logger.warning(f"Metric table generation failed: {e}")
            return {f"A{i}": "-" for i in range(1, 4)} | {f"B{i}": "-" for i in range(1, 4)} | {f"C{i}": "-" for i in range(1, 4)}
    
    def _generate_sales_table(self, p7_text: str, outline: dict) -> dict:
        """生成销量表"""
        prompt = f"""根据以下内容生成销量预测表。

【P7销量规划】
{p7_text}

输出 JSON：
- D1-D5: 未来5年市场总量
- E1-E5: 未来5年本产品销量
"""
        try:
            result = self._call_llm_json(prompt)
            # 确保有默认数据
            for key in [f"D{i}" for i in range(1, 6)] + [f"E{i}" for i in range(1, 6)]:
                if key not in result:
                    result[key] = "0"
            return result
        except Exception as e:
            logger.warning(f"Sales table generation failed: {e}")
            return {f"D{i}": "0" for i in range(1, 6)} | {f"E{i}": "0" for i in range(1, 6)}
    
    def _fill_template_a1(self, topic: str, title: str, sections: dict,
                          metric_table: dict, sales_table: dict) -> Path:
        """填充模板"""
        
        # 查找模板
        doc_gen_dir = Path(__file__).resolve().parent
        template_path = doc_gen_dir / "a1" / "A1-0060-V2 产品开发建议书模版.docx"
        
        if not template_path.exists():
            raise FileNotFoundError(f"模板文件未找到: {template_path}")
        
        self._report_progress(86, "读取模板...")
        doc = Document(str(template_path))
        
        # 替换标题
        self._report_progress(87, "替换标题...")
        self._replace_paragraph_text(doc, "T", title)
        
        # 替换正文
        for i in range(1, 10):
            key = f"P{i}"
            if key in sections:
                self._replace_paragraph_text(doc, f"Para{i}", sections[key])
        
        # 替换表格
        self._report_progress(95, "替换表格...")
        for key, value in {**metric_table, **sales_table}.items():
            self._replace_table_cell(doc, key, str(value))
        
        # 保存
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        filename = f"A1-{topic[:10]}-{timestamp}.docx"
        output_path = self.output_dir / filename
        
        self._report_progress(98, "保存文件...")
        doc.save(str(output_path))
        
        logger.info(f"Document saved to: {output_path}")
        return output_path
    
    def _replace_paragraph_text(self, doc, old_text: str, new_text: str):
        """替换段落文本"""
        for paragraph in doc.paragraphs:
            if old_text in paragraph.text:
                paragraph.text = paragraph.text.replace(old_text, new_text)
                for run in paragraph.runs:
                    run.font.name = "宋体"
                    if run._element.rPr is not None:
                        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(12)
                paragraph.paragraph_format.line_spacing = 1.5
                paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                break
    
    def _replace_table_cell(self, doc, old_text: str, new_text: str):
        """替换表格单元格"""
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        if old_text in paragraph.text:
                            paragraph.text = paragraph.text.replace(old_text, new_text)
                            for run in paragraph.runs:
                                run.font.name = "宋体"
                                if run._element.rPr is not None:
                                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                                run.font.size = Pt(10.5)
                            return
    
    def _generate_a2_1(self, topic: str) -> Dict[str, Any]:
        """生成市场调研报告"""
        self._report_progress(5, "读取知识库...")
        knowledge = self._load_knowledge("a2-1")
        
        self._report_progress(10, "生成全文规划...")
        outline = self._generate_outline_a2_1(topic, knowledge)
        
        self._report_progress(20, "生成报告标题...")
        title = self._generate_title_a2_1(topic, outline)
        
        self._report_progress(25, "开始逐页生成...")
        sections = {}
        total = 11
        
        for i in range(1, total + 1):
            key = f"P{i}"
            progress = 25 + int(50 * i / total)
            self._report_progress(progress, f"生成 {key}...")
            sections[key] = self._generate_section_a2_1(key, topic, outline, knowledge, sections)
        
        self._report_progress(85, "填充模板...")
        output_file = self._fill_template_a2_1(topic, title, sections)
        
        self._report_progress(100, "生成完成")
        
        return {
            "success": True,
            "output_file": str(output_file),
            "filename": output_file.name,
            "topic": topic,
            "doc_type": "a2-1"
        }
    
    def _generate_outline_a2_1(self, topic: str, knowledge: str) -> dict:
        """生成 A2-1 大纲"""
        prompt = f"""请为以下市场调研报告生成写作规划。

【主题】
{topic}

【知识库】
{knowledge}

输出 JSON：
- topic_summary: 调研主题概括
- market_volume: 市场容量
- competitive_landscape: 竞争格局
- customer_insight: 客户洞察
"""
        try:
            return self._call_llm_json(prompt)
        except Exception as e:
            logger.warning(f"Outline generation failed: {e}")
            return {
                "topic_summary": topic,
                "market_volume": "",
                "competitive_landscape": "",
                "customer_insight": ""
            }
    
    def _generate_title_a2_1(self, topic: str, outline: dict) -> str:
        """生成 A2-1 标题"""
        prompt = f"""为以下市场调研报告生成标题。

【主题】
{topic}

要求：格式为"XXX调研报告"，不超过20字，只输出标题。
"""
        try:
            return self._generate_with_model_api(prompt).strip()
        except Exception as e:
            logger.warning(f"Title generation failed: {e}")
            return f"{topic}调研报告"
    
    def _generate_section_a2_1(self, section_key: str, topic: str, outline: dict,
                              knowledge: str, previous: dict) -> str:
        """生成 A2-1 章节内容"""
        section_map = {
            "P1": "调研概况",
            "P2": "政策法规环境",
            "P3": "市场容量及趋势",
            "P4": "竞争格局",
            "P5": "运营场景",
            "P6": "客户调研情况",
            "P7": "客户关注点",
            "P8": "产品对位及打法",
            "P9": "竞品对标分析",
            "P10": "产品建议",
            "P11": "开发方向建议"
        }
        
        prev_text = "\n\n".join([f"{k}：{v[:150]}..." for k, v in previous.items()]) if previous else "无"
        
        prompt = f"""你是一个资深市场调研人员，正在撰写《市场调研报告》。

【主题】
{topic}

【知识库】
{knowledge}

【规划】
{json.dumps(outline, ensure_ascii=False)}

【已完成页面】
{prev_text}

【当前页面】
{section_key} - {section_map.get(section_key, section_key)}

输出要求：只输出正文，180-300字，专业客观。
"""
        try:
            return self._generate_with_model_api(prompt).strip()
        except Exception as e:
            logger.warning(f"Section {section_key} generation failed: {e}")
            return f"（待生成：{section_map.get(section_key, section_key)}）"
    
    def _fill_template_a2_1(self, topic: str, title: str, sections: dict) -> Path:
        """填充 A2-1 PPT 模板"""
        from pptx import Presentation
        from pptx.util import Pt
        from pptx.enum.text import PP_ALIGN
        
        doc_gen_dir = Path(__file__).resolve().parent
        template_path = doc_gen_dir / "a2-1" / "A2-0090-V2 市场调研报告模版.pptx"
        
        if not template_path.exists():
            raise FileNotFoundError(f"模板文件未找到: {template_path}")
        
        self._report_progress(86, "读取模板...")
        prs = Presentation(str(template_path))
        
        # 替换标题
        self._report_progress(87, "替换标题...")
        self._replace_ppt_text(prs, 1, "T", title)
        
        # 替换日期
        date_text = f"{datetime.now().year}年{datetime.now().month}月"
        self._replace_ppt_text(prs, 1, "D", date_text)
        
        # 替换正文
        for i in range(1, 12):
            key = f"P{i}"
            if key in sections:
                self._replace_ppt_text(prs, i + 2, key, sections[key])
        
        # 保存
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        filename = f"A2-{topic[:10]}-{timestamp}.pptx"
        output_path = self.output_dir / filename
        
        self._report_progress(98, "保存文件...")
        prs.save(str(output_path))
        
        logger.info(f"Document saved to: {output_path}")
        return output_path
    
    def _replace_ppt_text(self, prs: 'Presentation', slide_num: int, old_text: str, new_text: str):
        """替换 PPT 文本"""
        if slide_num < 1 or slide_num > len(prs.slides):
            return
        
        slide = prs.slides[slide_num - 1]
        
        for shape in slide.shapes:
            if hasattr(shape, "text_frame"):
                if old_text in shape.text:
                    tf = shape.text_frame
                    tf.clear()
                    p = tf.paragraphs[0]
                    p.add_run().text = new_text
                    return
            
            if hasattr(shape, "has_table") and shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        if old_text in cell.text:
                            tf = cell.text_frame
                            tf.clear()
                            p = tf.paragraphs[0]
                            p.add_run().text = new_text
                            return

    def _generate_a2_2(self, topic: str) -> Dict[str, Any]:
        """生成整车技术路线与初步方案"""
        # 使用独立脚本生成
        script_path = Path(__file__).resolve().parent / "a2-2" / "a2-2.py"
        if not script_path.exists():
            raise FileNotFoundError(f"脚本未找到: {script_path}")
        
        import subprocess
        cmd = [
            get_generator_python(),
            str(script_path)
        ]
        
        # 通过环境变量传递主题和租户ID
        env = os.environ.copy()
        env["DOC_GEN_TOPIC"] = topic
        env["DOC_GEN_OUTPUT"] = str(self.output_dir)
        env["DOC_GEN_TENANT_ID"] = self.tenant_id
        
        # 在脚本所在目录执行
        script_dir = script_path.parent
        result = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(script_dir), timeout=1800)
        
        if result.returncode != 0:
            raise RuntimeError(f"A2-2生成失败: {result.stderr}")
        
        # 解析输出文件
        for line in result.stdout.split("\n"):
            if "输出文件:" in line:
                output_file = line.split("输出文件:")[1].strip()
                return {
                    "success": True,
                    "output_file": output_file,
                    "filename": Path(output_file).name,
                    "topic": topic,
                    "doc_type": "a2-2"
                }
        
        raise RuntimeError("未找到输出文件")

    def _generate_a2_3(self, topic: str) -> Dict[str, Any]:
        """生成项目策划书"""
        script_path = Path(__file__).resolve().parent / "a2-3" / "a2-3.py"
        if not script_path.exists():
            raise FileNotFoundError(f"脚本未找到: {script_path}")
        
        import subprocess
        cmd = [
            get_generator_python(),
            str(script_path)
        ]
        
        # 通过环境变量传递主题和租户ID
        env = os.environ.copy()
        env["DOC_GEN_TOPIC"] = topic
        env["DOC_GEN_OUTPUT"] = str(self.output_dir)
        env["DOC_GEN_TENANT_ID"] = self.tenant_id
        
        # 在脚本所在目录执行
        script_dir = script_path.parent
        result = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(script_dir), timeout=1800)
        
        if result.returncode != 0:
            raise RuntimeError(f"A2-3生成失败: {result.stderr}")
        
        for line in result.stdout.split("\n"):
            if "输出文件:" in line:
                output_file = line.split("输出文件:")[1].strip()
                return {
                    "success": True,
                    "output_file": output_file,
                    "filename": Path(output_file).name,
                    "topic": topic,
                    "doc_type": "a2-3"
                }
        
        raise RuntimeError("未找到输出文件")

    def _generate_a3(self, topic: str) -> Dict[str, Any]:
        """生成项目可研报告"""
        script_path = Path(__file__).resolve().parent / "a3" / "a3.py"
        if not script_path.exists():
            raise FileNotFoundError(f"脚本未找到: {script_path}")
        
        import subprocess
        cmd = [
            get_generator_python(),
            str(script_path)
        ]
        
        env = os.environ.copy()
        env["DOC_GEN_TOPIC"] = topic
        env["DOC_GEN_OUTPUT"] = str(self.output_dir)
        env["DOC_GEN_TENANT_ID"] = self.tenant_id
        
        # 在脚本所在目录执行
        script_dir = script_path.parent
        result = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(script_dir), timeout=1800)
        
        if result.returncode != 0:
            raise RuntimeError(f"A3生成失败: {result.stderr}")
        
        for line in result.stdout.split("\n"):
            if "输出文件:" in line:
                output_file = line.split("输出文件:")[1].strip()
                return {
                    "success": True,
                    "output_file": output_file,
                    "filename": Path(output_file).name,
                    "topic": topic,
                    "doc_type": "a3"
                }
        
        raise RuntimeError("未找到输出文件")


def main():
    """命令行入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description="文档生成工具")
    parser.add_argument("--topic", "-t", required=True, help="文档主题")
    parser.add_argument("--type", choices=list(DOC_SCRIPT_CONFIG.keys()), default="a1", help="文档类型")
    parser.add_argument("--output", "-o", default="/tmp", help="输出目录")
    parser.add_argument("--tenant-id", required=True, help="租户ID")
    parser.add_argument("--log-file", help="日志文件路径（用于实时日志流）")
    parser.add_argument("--llm-id", help="模型ID（格式: llm_name@factory）")
    parser.add_argument("--reference-file", help="外部参考资料抽取后的纯文本文件路径")
    
    args = parser.parse_args()
    
    def progress(p, m):
        print(f"[{p}%] {m}")
    
    generator = DocumentGenerator(
        tenant_id=args.tenant_id,
        output_dir=args.output,
        progress_callback=progress,
        log_file=args.log_file,
        llm_id=args.llm_id,
        reference_file=args.reference_file,
    )
    
    try:
        result = generator.generate(args.type, args.topic)
        print(f"\n生成成功！")
        print(f"输出文件: {result['output_file']}")
    except Exception as e:
        print(f"\n生成失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
