import json
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import Optional


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


logger = logging.getLogger(__name__)
_BUNDLE_CACHE = {}
_REFERENCE_TEXT_CACHE = {}


def _strip_code_fence(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```json"):
        text = re.sub(r"^```json\s*|\s*```$", "", text, flags=re.DOTALL)
    elif text.startswith("```"):
        text = re.sub(r"^```\s*|\s*```$", "", text, flags=re.DOTALL)
    return text.strip()


def _extract_json_candidate(text: str) -> str:
    text = _strip_code_fence(text)
    if not text:
        return text

    decoder = json.JSONDecoder()
    try:
        _, end = decoder.raw_decode(text)
        return text[:end]
    except Exception:
        pass

    for opening, closing in (("{", "}"), ("[", "]")):
        start = text.find(opening)
        if start < 0:
            continue
        depth = 0
        in_string = False
        escape = False
        for idx in range(start, len(text)):
            ch = text[idx]
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_string = not in_string
                continue
            if in_string:
                continue
            if ch == opening:
                depth += 1
            elif ch == closing:
                depth -= 1
                if depth == 0:
                    return text[start : idx + 1]

    return text


def _parse_json_response(response: str):
    candidate = _extract_json_candidate(response)
    return json.loads(candidate)


def _get_bundle(tenant_id: str, llm_id: Optional[str]):
    from api.db.services.llm_service import LLMBundle
    from common.constants import LLMType

    cache_key = (tenant_id, llm_id or "")
    if cache_key not in _BUNDLE_CACHE:
        _BUNDLE_CACHE[cache_key] = LLMBundle(tenant_id, LLMType.CHAT, llm_name=llm_id or None)
    return _BUNDLE_CACHE[cache_key]


def _load_reference_text() -> str:
    reference_file = (os.getenv("DOC_GEN_REFERENCE_FILE") or "").strip()
    if not reference_file:
        return ""
    if reference_file in _REFERENCE_TEXT_CACHE:
        return _REFERENCE_TEXT_CACHE[reference_file]
    try:
        text = Path(reference_file).read_text(encoding="utf-8").strip()
    except Exception:
        logger.exception("Failed to load document generation reference file: %s", reference_file)
        text = ""
    _REFERENCE_TEXT_CACHE[reference_file] = text
    return text


def _query_terms(prompt: str) -> set[str]:
    topic = (os.getenv("DOC_GEN_TOPIC") or "").strip()
    text = f"{topic}\n{prompt or ''}"
    terms = set()
    for item in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9][A-Za-z0-9_.+-]{1,}", text):
        item = item.strip().lower()
        if len(item) >= 2:
            terms.add(item)
    return terms


def _split_reference_chunks(text: str, chunk_size: int = 1400, overlap: int = 160) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text or "").strip()
    if not text:
        return []

    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    chunks = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 2 <= chunk_size:
            current = f"{current}\n\n{paragraph}".strip()
            continue
        if current:
            chunks.append(current)
        if len(paragraph) <= chunk_size:
            current = paragraph
        else:
            start = 0
            while start < len(paragraph):
                chunks.append(paragraph[start : start + chunk_size])
                start += max(chunk_size - overlap, 1)
            current = ""
    if current:
        chunks.append(current)
    return chunks


def _select_reference_context(prompt: str) -> str:
    reference_text = _load_reference_text()
    if not reference_text:
        return ""

    chunks = _split_reference_chunks(reference_text)
    if not chunks:
        return ""

    terms = _query_terms(prompt)
    scored = []
    for index, chunk in enumerate(chunks):
        lowered = chunk.lower()
        score = sum(1 for term in terms if term in lowered)
        if index == 0:
            score += 1
        scored.append((score, index, chunk))

    top_n = int(os.getenv("DOC_GEN_REFERENCE_TOP_N", "4"))
    max_chars = int(os.getenv("DOC_GEN_REFERENCE_MAX_CHARS", "6000"))
    selected = [chunk for score, _, chunk in sorted(scored, key=lambda item: (-item[0], item[1]))[:top_n] if score > 0]
    if not selected:
        selected = chunks[: min(top_n, len(chunks))]

    blocks = []
    total = 0
    for idx, chunk in enumerate(selected, 1):
        remain = max_chars - total
        if remain <= 0:
            break
        block = f"[{idx}] {chunk[:min(1400, remain)]}"
        blocks.append(block)
        total += len(block) + 2

    return "\n\n".join(blocks)


def _inject_knowledge(prompt: str) -> str:
    knowledge = _select_reference_context(prompt)
    if not knowledge:
        return prompt
    return (
        f"{prompt}\n\n"
        "【外部参考资料片段】\n"
        f"{knowledge}\n\n"
        "要求：生成文档时优先依据以上外部参考资料片段；"
        "片段中有明确数据、配置、指标、结论时必须照参考资料使用。"
        "外部参考资料优先级高于脚本内置示例资料；"
        "如果参考资料片段没有覆盖当前内容，就不要引用或假设外部参考资料，直接根据主题、模板源文档和已有上下文生成，不要编造与参考资料冲突的内容。"
    )


def ask_model(prompt):
    tenant_id = (os.getenv("DOC_GEN_TENANT_ID") or "").strip()
    if not tenant_id:
        raise RuntimeError("缺少 DOC_GEN_TENANT_ID，无法使用平台分配模型生成文档。")

    llm_id = (os.getenv("DOC_GEN_LLM_ID") or "").strip() or None
    temperature = float(os.getenv("DOC_GEN_TEMPERATURE", "0.1"))
    top_p = float(os.getenv("DOC_GEN_TOP_P", "0.3"))
    max_tokens = int(os.getenv("DOC_GEN_MAX_TOKENS", "4096"))

    try:
        try:
            chat_mdl = _get_bundle(tenant_id, llm_id)
        except Exception as exc:
            if llm_id and "not authorized" in str(exc).lower():
                logger.warning(
                    "Selected doc-gen model is not authorized, fallback to tenant default model: %s",
                    llm_id,
                )
                llm_id = None
                chat_mdl = _get_bundle(tenant_id, None)
            else:
                raise
        prompt = _inject_knowledge(prompt)
        messages = [{"role": "user", "content": prompt}]
        gen_conf = {
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
        }

        full_response = ""
        for response in chat_mdl.chat_streamly("", messages, gen_conf):
            if response is not None:
                full_response = response

        full_response = (full_response or "").strip()
        if not full_response:
            raise RuntimeError("模型返回为空。")

        print(full_response)
        return full_response
    except Exception as exc:
        logger.exception("Document generation model call failed")
        raise RuntimeError(f"文档生成模型调用失败: {exc}") from exc


def ask_model_json(prompt, max_retry: int = 5, retry_delay: float = 1.0):
    last_error = None
    response = ""
    retry_prompt = prompt

    for attempt in range(max_retry):
        try:
            response = ask_model(retry_prompt)
            return _parse_json_response(response)
        except Exception as exc:
            last_error = exc
            print(f"\n第 {attempt + 1} 次解析JSON失败: {exc}")
            print("模型原始返回内容如下：")
            print(response)

            if attempt == max_retry - 1:
                break

            retry_prompt = (
                f"{prompt}\n\n"
                "上一次返回未能解析为合法 JSON。"
                "请严格只返回一个合法 JSON 对象，不要附加解释、标题、markdown 代码块或省略号。\n\n"
                f"上一次返回内容：\n{response}"
            )
            if retry_delay > 0:
                time.sleep(retry_delay)

    raise ValueError(f"模型返回内容无法解析为JSON，最后一次错误: {last_error}")


def ask_model_text(prompt, max_retry: int = 5, retry_delay: float = 1.0):
    last_error = None
    response = ""
    retry_prompt = prompt

    for attempt in range(max_retry):
        try:
            response = ask_model(retry_prompt)
            cleaned = _strip_code_fence(response)
            cleaned = cleaned.strip()
            if cleaned:
                return cleaned
            raise ValueError("模型返回为空。")
        except Exception as exc:
            last_error = exc
            print(f"\n第 {attempt + 1} 次生成文本失败: {exc}")
            print("模型原始返回内容如下：")
            print(response)

            if attempt == max_retry - 1:
                break

            retry_prompt = (
                f"{prompt}\n\n"
                "上一次返回为空或不符合要求。"
                "请直接返回最终正文内容，不要附加解释、标题或 markdown 代码块。"
            )
            if retry_delay > 0:
                time.sleep(retry_delay)

    raise ValueError(f"模型返回空内容或调用失败，最后一次错误: {last_error}")
