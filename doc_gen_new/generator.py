#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一文档生成器
调用 doc_gen_new 目录下各文档类型的生成脚本
"""

import os
import sys
import json
import uuid
import logging
import traceback
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Callable
from concurrent.futures import ThreadPoolExecutor, Future

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 获取 doc_gen_new 目录路径
DOC_GEN_NEW_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = {
    "a1": DOC_GEN_NEW_DIR / "a1" / "a1.py",
    "a2-1": DOC_GEN_NEW_DIR / "a2-1" / "a2-1.py",
    "a2-2": DOC_GEN_NEW_DIR / "a2-2" / "a2-2.py",
    "a2-3": DOC_GEN_NEW_DIR / "a2-3" / "a2-3.py",
    "a3": DOC_GEN_NEW_DIR / "a3" / "a3.py",
}

# 文档类型元信息
DOC_TYPES_META = {
    "a1": {
        "name": "产品开发建议书",
        "template": "A1-0060-V2 产品开发建议书模版.docx",
        "output_ext": ".docx",
        "knowledge": "a1-knowledge.md",
    },
    "a2-1": {
        "name": "市场调研报告",
        "template": "A2-0090-V2 市场调研报告模版.pptx",
        "output_ext": ".pptx",
        "knowledge": "a2-1-knowledge.md",
    },
    "a2-2": {
        "name": "整车技术路线与初步方案",
        "template": "A2-0180-V2 整车技术路线和初步方案模版.pptx",
        "output_ext": ".pptx",
        "knowledge": "a2-2-knowledge.md",
    },
    "a2-3": {
        "name": "项目策划书",
        "template": "A2-0220-CPR3.1.3-V3 项目策划书模版.docx",
        "output_ext": ".docx",
        "knowledge": "a2-3-knowledge.md",
    },
    "a3": {
        "name": "初版质量目标",
        "template": "A3-0250-V2 初版质量目标模版.xlsx",
        "output_ext": ".xlsx",
        "knowledge": "",
    },
}


class DocumentGenerator:
    """
    文档生成器
    通过子进程调用各文档类型的生成脚本
    """

    def __init__(self, output_dir: str, python_path: Optional[str] = None):
        """
        初始化生成器

        Args:
            output_dir: 输出目录路径
            python_path: Python 解释器路径，默认为 sys.executable
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.python_path = python_path or sys.executable
        self.venv_python = str(DOC_GEN_NEW_DIR / ".venv" / "bin" / "python3")

        # 检查 venv 是否存在
        if os.path.exists(self.venv_python):
            self.python_path = self.venv_python

    def generate(
        self,
        doc_type: str,
        topic: str,
        llm_config: Optional[Dict[str, Any]] = None,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> Dict[str, Any]:
        """
        生成文档

        Args:
            doc_type: 文档类型，如 'a1', 'a2-1' 等
            topic: 主题
            llm_config: LLM 配置，包含 api_key, base_url, model 等
            progress_callback: 进度回调函数，接收 (progress, message) 参数

        Returns:
            包含生成结果的字典
        """
        if doc_type not in SCRIPTS_DIR:
            raise ValueError(f"不支持的文档类型: {doc_type}")

        script_path = SCRIPTS_DIR[doc_type]
        if not script_path.exists():
            raise FileNotFoundError(f"生成脚本不存在: {script_path}")

        meta = DOC_TYPES_META.get(doc_type, {})
        doc_name = meta.get("name", doc_type)
        output_ext = meta.get("output_ext", ".docx")

        # 生成输出文件名（使用 UUID 避免中文编码问题）
        task_id = str(uuid.uuid4())
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{doc_type.upper()}-{topic[:10]}-{timestamp}{output_ext}"
        output_file = self.output_dir / output_filename

        # 构建环境变量
        env = os.environ.copy()

        # 如果有 LLM 配置，添加到环境变量
        if llm_config:
            if llm_config.get("api_key"):
                env["LLM_API_KEY"] = llm_config["api_key"]
            if llm_config.get("base_url"):
                env["LLM_BASE_URL"] = llm_config["base_url"]
            if llm_config.get("model"):
                env["LLM_MODEL"] = llm_config["model"]

        # 默认 LLM 配置（如果环境变量已设置）
        env.setdefault("LLM_API_KEY", os.environ.get("LLM_API_KEY", ""))
        env.setdefault("LLM_BASE_URL", os.environ.get("LLM_BASE_URL", ""))
        env.setdefault("LLM_MODEL", os.environ.get("LLM_MODEL", ""))

        try:
            if progress_callback:
                progress_callback(5, f"开始生成 {doc_name}...")

            # 运行生成脚本
            logger.info(f"Running script: {script_path} with topic: {topic}")

            result = subprocess.run(
                [
                    self.python_path,
                    str(script_path),
                ],
                input=topic.encode("utf-8"),
                capture_output=True,
                env=env,
                timeout=600,  # 10 分钟超时
            )

            if result.returncode != 0:
                error_msg = result.stderr.decode("utf-8", errors="replace")
                logger.error(f"Script error: {error_msg}")
                raise RuntimeError(f"生成脚本执行失败: {error_msg}")

            if progress_callback:
                progress_callback(90, "保存文档...")

            # 脚本会生成 output.docx 到脚本目录，我们复制到输出目录
            script_output = script_path.parent / f"output{output_ext}"
            if script_output.exists():
                import shutil
                shutil.copy2(script_output, output_file)
                logger.info(f"Copied output to: {output_file}")
            else:
                # 尝试在脚本目录找到最新的输出文件
                script_dir = script_path.parent
                for ext in ["*.docx", "*.pptx", "*.xlsx"]:
                    files = list(script_dir.glob(ext))
                    if files:
                        latest = max(files, key=lambda f: f.stat().st_mtime)
                        import shutil
                        shutil.copy2(latest, output_file)
                        logger.info(f"Copied {latest} to: {output_file}")
                        break

            if not output_file.exists():
                raise RuntimeError(f"生成完成但未找到输出文件")

            if progress_callback:
                progress_callback(100, "生成完成")

            return {
                "success": True,
                "task_id": task_id,
                "output_file": str(output_file),
                "output_filename": output_filename,
                "doc_type": doc_type,
                "topic": topic,
            }

        except subprocess.TimeoutExpired:
            raise RuntimeError("生成超时（10分钟）")
        except Exception as e:
            logger.error(f"Generation error: {traceback.format_exc()}")
            raise RuntimeError(f"生成失败: {str(e)}")


def get_available_doc_types() -> list:
    """获取可用的文档类型列表"""
    available = []
    for doc_type, meta in DOC_TYPES_META.items():
        script_path = SCRIPTS_DIR.get(doc_type)
        if script_path and script_path.exists():
            available.append({
                "id": doc_type,
                "name": meta["name"],
                "template": meta["template"],
                "output_ext": meta["output_ext"],
            })
    return available


if __name__ == "__main__":
    # 测试代码
    import sys

    if len(sys.argv) > 1:
        topic = sys.argv[1]
    else:
        topic = input("请输入文档主题: ").strip()

    if not topic:
        print("主题不能为空")
        sys.exit(1)

    generator = DocumentGenerator("/tmp/doc-gen-output")

    def progress(prog, msg):
        print(f"[{prog}%] {msg}")

    try:
        result = generator.generate("a1", topic, progress_callback=progress)
        print(f"\n生成成功!")
        print(f"输出文件: {result['output_file']}")
    except Exception as e:
        print(f"\n生成失败: {e}")
        sys.exit(1)
