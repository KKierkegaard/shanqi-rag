#
#  Copyright 2025 The InfiniFlow Authors. All Rights Reserved.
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

import io
import json
import logging
import mimetypes
import os
import re
import zipfile

import numpy as np
from PIL import Image

from common.constants import LLMType
from api.db.services.llm_service import LLMBundle
from deepdoc.vision import OCR
from rag.nlp import naive_merge, rag_tokenizer, tokenize, tokenize_chunks
from common.string_utils import clean_markdown_block

ocr = OCR()
DEFAULT_CHUNK_TOKEN_NUM = 2000
DEFAULT_OVERLAPPED_PERCENT = 10

# Gemini supported MIME types
VIDEO_EXTS = [".mp4", ".mov", ".avi", ".flv", ".mpeg", ".mpg", ".webm", ".wmv", ".3gp", ".3gpp", ".mkv"]

_logger = logging.getLogger("rag.app.picture")


def _tokenize_markdown(markdown_content: str, doc: dict, eng: bool, parser_config: dict | None):
    parser_config = parser_config or {}
    sections = [(line, "") for line in markdown_content.splitlines() if line.strip()]
    if not sections and markdown_content.strip():
        sections = [(markdown_content, "")]
    chunks = naive_merge(
        sections,
        int(parser_config.get("chunk_token_num", DEFAULT_CHUNK_TOKEN_NUM)),
        parser_config.get("delimiter", "\n!?。；！？"),
        int(parser_config.get("overlapped_percent", DEFAULT_OVERLAPPED_PERCENT)),
    )
    return tokenize_chunks(chunks, doc, eng)


def _parse_image_via_mineru_api(binary: bytes, filename: str, lang: str = "Chinese",
                                 callback=None) -> tuple[list, list]:
    """
    Send image directly to the MinerU API server for OCR + layout analysis.
    Returns (sections, tables) where sections are (text, position_tag) tuples.
    """
    mineru_api = os.environ.get("MINERU_APISERVER", "http://host.docker.internal:8005").rstrip("/")
    if not mineru_api:
        return [], []

    import requests as _req
    import tempfile as _tmpf

    _logger.info(f"[MinerU image] calling {mineru_api}/file_parse")

    lang_map = {"chinese": "ch", "chinese_cht": "chinese_cht",
                "english": "en", "korean": "korean", "japanese": "japan",
                "japan": "japan"}
    lang_code = lang_map.get(lang.lower(), "ch")

    mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    upload_filename = filename
    upload_binary = binary
    if mime_type not in {"image/jpeg", "image/png", "image/bmp"}:
        try:
            image = Image.open(io.BytesIO(binary))
            image.seek(0)
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, format="PNG")
            upload_binary = buffer.getvalue()
            upload_filename = f"{os.path.splitext(filename)[0]}.png"
            mime_type = "image/png"
        except Exception as exc:
            _logger.warning(f"[MinerU image] failed to normalize image {filename}: {exc}")

    files = {"files": (upload_filename, upload_binary, mime_type)}
    data = {
        "lang_list": lang_code,
        "backend": "pipeline",
        "formula_enable": False,
        "table_enable": True,
        "return_md": True,
        "return_middle_json": True,
        "return_model_output": False,
        "return_content_list": True,
        "return_images": False,
        "response_format_zip": True,
    }

    try:
        resp = _req.post(
            f"{mineru_api}/file_parse",
            files=files, data=data,
            timeout=300
        )
        resp.raise_for_status()
    except Exception as e:
        _logger.warning(f"[MinerU image] API call failed: {e}")
        return [], []

    content_type = resp.headers.get("Content-Type", "")
    if "zip" not in content_type.lower():
        _logger.warning(f"[MinerU image] unexpected content-type: {content_type}")
        return [], []

    with _tmpf.TemporaryDirectory() as tmpdir:
        from pathlib import Path
        from deepdoc.parser.mineru_parser import MinerUParser
        from deepdoc.parser.pdf_parser import RAGFlowPdfParser

        zip_path = os.path.join(tmpdir, "output.zip")
        with open(zip_path, "wb") as f:
            f.write(resp.content)

        stem = os.path.splitext(filename)[0]
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmpdir)

        parser = MinerUParser(mineru_path=os.environ.get("MINERU_EXECUTABLE", "mineru"), mineru_api=mineru_api)
        output_dir = Path(tmpdir)
        markdown_text = parser._read_markdown_output(output_dir, stem, method="pipeline")
        markdown_text = parser._sanitize_markdown_content(markdown_text)

        try:
            blocks = parser._read_output(output_dir, stem, method="pipeline", backend="pipeline")
        except FileNotFoundError:
            if markdown_text:
                return parser._markdown_to_sections(markdown_text), []
            _logger.warning(f"[MinerU image] no content_list found for {filename}")
            return [], []

        sections = parser._markdown_to_sections(markdown_text)
        if not sections:
            raw_sections = parser._transfer_to_sections(blocks)
            sections = []
            for item in raw_sections:
                text = item[0] if isinstance(item, (list, tuple)) else str(item)
                text = RAGFlowPdfParser.remove_tag(text).strip()
                if text:
                    sections.append((text, ""))

        tables = parser._transfer_to_tables(blocks)
        return sections, tables

    return [], []


def chunk(filename, binary, tenant_id, lang, callback=None, parser_config=None, **kwargs):
    doc = {
        "docnm_kwd": filename,
        "title_tks": rag_tokenizer.tokenize(re.sub(r"\.[a-zA-Z]+$", "", filename)),
    }
    eng = lang.lower() == "english"

    # Get layout_recognizer from parser_config
    layout_recognizer = ""
    if parser_config and isinstance(parser_config, dict):
        layout_recognizer = parser_config.get("layout_recognize", "")

    # If layout_recognizer is not set, use MinerU as default
    if not layout_recognizer:
        layout_recognizer = "MinerU"

    name = layout_recognizer.strip().lower()
    callback(0.1, f"[{layout_recognizer}] Starting image parse...")

    if any(filename.lower().endswith(ext) for ext in VIDEO_EXTS):
        try:
            doc.update({"doc_type_kwd": "video"})
            cv_mdl = LLMBundle(tenant_id, llm_type=LLMType.IMAGE2TEXT, lang=lang)
            ans = cv_mdl.chat(system="", history=[], gen_conf={}, video_bytes=binary, filename=filename)
            callback(0.8, "CV LLM respond: %s ..." % ans[:32])
            ans += "\n" + ans
            tokenize(doc, ans, eng)
            return [doc]
        except Exception as e:
            callback(prog=-1, msg=str(e))
            return []

    try:
        if name == "fireredocr":
            # Use FireredOCR service
            try:
                from deepdoc.parser.firered_ocr_parser import FireredOcrParser
                firered_parser = FireredOcrParser()

                if not firered_parser._is_service_available():
                    raise RuntimeError("[FireredOCR] Service not available")

                callback(0.2, "[FireredOCR] Uploading image to OCR service...")
                markdown_content = firered_parser._call_ocr_service(binary, filename, callback)

                if markdown_content:
                    callback(0.8, "[FireredOCR] Image parse done.")
                    return _tokenize_markdown(markdown_content, doc, eng, parser_config)
                else:
                    raise RuntimeError("[FireredOCR] No content extracted")
            except RuntimeError as e:
                callback(-1, f"[FireredOCR] Failed: {str(e)}")
                return []
        elif name == "mineru":
            # Use MinerU API
            use_mineru = bool(os.environ.get("MINERU_APISERVER", "").strip())
            if not use_mineru:
                callback(-1, "[MinerU] MINERU_APISERVER not configured")
                return []

            callback(0.2, "[MinerU] Parsing image via API...")
            sections, tables = _parse_image_via_mineru_api(
                binary,
                filename,
                lang=lang,
                callback=callback,
            )
            if sections or tables:
                markdown_text = "\n\n".join([text for text, _ in sections if text]).strip()
                res = (
                    _tokenize_markdown(markdown_text, doc, eng, parser_config)
                    if markdown_text
                    else []
                )
                from rag.nlp import tokenize_table
                if not res:
                    res.extend(tokenize_table(tables, doc, eng))
                callback(0.8, "[MinerU] Image parse done.")
                return res
            else:
                callback(-1, "[MinerU] No content extracted")
                return []
        else:
            # DeepDOC or default: use local OCR + CV LLM
            callback(0.2, "[DeepDOC] Running local OCR...")

            img = Image.open(io.BytesIO(binary)).convert("RGB")
            doc.update({
                "image": img,
                "doc_type_kwd": "image",
            })
            bxs = ocr(np.array(img))
            txt = "\n".join([t[0] for _, t in bxs if t[0]])
            callback(0.4, "Finish OCR: (%s ...)" % txt[:12])

            if (eng and len(txt.split()) > 32) or len(txt) > 32:
                tokenize(doc, txt, eng)
                callback(0.8, "OCR results is too long to use CV LLM.")
                return [doc]

            try:
                callback(0.4, "Use CV LLM to describe the picture.")
                cv_mdl = LLMBundle(tenant_id, LLMType.IMAGE2TEXT, lang=lang)
                img_binary = io.BytesIO()
                img.save(img_binary, format="JPEG")
                img_binary.seek(0)
                ans = cv_mdl.describe(img_binary.read())
                callback(0.8, "CV LLM respond: %s ..." % ans[:32])
                txt += "\n" + ans
                tokenize(doc, txt, eng)
                return [doc]
            except Exception as e:
                callback(-1, f"[DeepDOC] CV LLM failed: {str(e)}")
                return []
    except Exception as e:
        callback(prog=-1, msg=str(e))
        return []

    return []


def vision_llm_chunk(binary, vision_model, prompt=None, callback=None):
    """
    A simple wrapper to process image to markdown texts via VLM.
    Falls back to MinerU API if available, then to the provided vision_model.

    Returns:
        Simple markdown texts generated by VLM.
    """
    callback = callback or (lambda prog, msg: None)

    # Try MinerU API first if enabled
    use_mineru = bool(os.environ.get("MINERU_APISERVER", "").strip())
    if use_mineru:
        mineru_api = os.environ.get("MINERU_APISERVER", "http://host.docker.internal:8005")
        if mineru_api:
            try:
                img_obj = Image.open(io.BytesIO(binary) if isinstance(binary, bytes) else binary)
                buf = io.BytesIO()
                fmt = "PNG" if img_obj.mode in ("RGBA", "P") else "JPEG"
                img_obj.save(buf, format=fmt)
                buf.seek(0)
                fname = "image." + fmt.lower()
                sections, _ = _parse_image_via_mineru_api(buf.read(), fname, lang="ch", callback=callback)
                if sections:
                    txt = "\n".join(t for t, _ in sections)
                    return txt
            except Exception as e:
                _logger.warning(f"[vision_llm_chunk] MinerU fallback failed: {e}")

    img = binary
    txt = ""

    try:
        with io.BytesIO() as img_binary:
            try:
                img.save(img_binary, format="JPEG")
            except Exception:
                img_binary.seek(0)
                img_binary.truncate()
                img.save(img_binary, format="PNG")

            img_binary.seek(0)
            ans = clean_markdown_block(vision_model.describe_with_prompt(img_binary.read(), prompt))
            txt += "\n" + ans
            return txt

    except Exception as e:
        callback(-1, str(e))

    return ""
