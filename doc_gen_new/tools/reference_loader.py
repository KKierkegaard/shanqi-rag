import os
from pathlib import Path


REFERENCE_USAGE_RULES = """【参考资料使用规则】
1. 外部参考资料是可选输入；如果本次未上传资料或未选择示例资料，本次生成就不使用外部参考资料，也不要声称已读取外部资料。
2. 如果外部参考资料中存在与主题相关的明确事实、参数、结论或数据，优先采用，并与源文档、模板要求保持一致。
3. 如果没有外部参考资料，或外部参考资料没有覆盖当前内容，就不要引用或假设外部参考资料，直接根据用户主题、源文档摘要、源文档原文和模板要求生成。
4. 不要回退到项目内置示例知识库；不得因为缺少外部参考资料而拒绝生成。"""


def build_reference_context(reference_text: str) -> str:
    body = reference_text.strip() if reference_text and reference_text.strip() else "无，本次不使用外部参考资料"
    return f"【外部参考资料（可选，本次上传/选择）】\n{body}\n\n{REFERENCE_USAGE_RULES}"


def _read_docx(path: Path) -> str:
    try:
        from docx import Document
    except Exception:
        return ""
    doc = Document(str(path))
    parts = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)
    for table in doc.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if values:
                parts.append(" | ".join(values))
    return "\n".join(parts)


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except Exception:
        return ""
    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()


def _read_reference_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _read_docx(path)
    if suffix == ".pdf":
        return _read_pdf(path)
    return path.read_text(encoding="utf-8", errors="ignore")


def read_uploaded_references(max_chars_per_file=120000):
    """Read per-task reference files passed by the Flask app.

    Existing demo markdown files in the project root are examples only and are
    intentionally not loaded by default.
    """
    raw_paths = os.environ.get("DOC_GEN_REFERENCE_FILES", "").strip()
    if not raw_paths:
        raw_paths = os.environ.get("DOC_GEN_REFERENCE_FILE", "").strip()
    if not raw_paths:
        return "", ""

    blocks = []
    for index, raw_path in enumerate(raw_paths.split(os.pathsep), start=1):
        path = Path(raw_path).expanduser()
        if not path.exists() or not path.is_file():
            continue
        try:
            text = _read_reference_file(path).strip()
        except Exception as exc:
            blocks.append(f"【参考资料{index}读取失败：{path.name}】\n{exc}")
            continue
        if max_chars_per_file and len(text) > max_chars_per_file:
            text = text[:max_chars_per_file] + "\n\n[内容已截断]"
        blocks.append(f"【参考资料{index}：{path.name}】\n{text}")

    reference_text = "\n\n".join(blocks).strip()
    if reference_text:
        return reference_text, REFERENCE_USAGE_RULES
    return "", REFERENCE_USAGE_RULES
