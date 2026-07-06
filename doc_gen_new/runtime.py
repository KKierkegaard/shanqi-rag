import os
from pathlib import Path


def get_topic(prompt: str = "请输入文档主题: ") -> str:
    topic = (os.getenv("DOC_GEN_TOPIC") or "").strip()
    if topic:
        print(f"{prompt}{topic}")
        return topic

    topic = input(prompt).strip()
    if not topic:
        raise ValueError("主题不能为空。")
    return topic


def resolve_output_path(current_dir: str, filename: str) -> str:
    output_root = (os.getenv("DOC_GEN_OUTPUT") or "").strip()
    if output_root:
        output_dir = Path(output_root)
        output_dir.mkdir(parents=True, exist_ok=True)
        return str((output_dir / filename).resolve())
    return str((Path(current_dir) / filename).resolve())
