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
import base64
import io
import logging
import mimetypes
import os
import tempfile
from abc import ABC
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from agent.tools.base import ToolBase, ToolMeta, ToolParamBase
from api.db import FileType
from api.db.services.file_service import FileService
from api.utils.file_utils import filename_type, read_potential_broken_pdf
from common.connection_utils import timeout
from deepdoc.parser.mineru_parser import MinerUParser
from deepdoc.parser.pdf_parser import RAGFlowPdfParser


class MinerUOCRParam(ToolParamBase):
    """
    OCR 识别组件，将上传文档解析为 Markdown。
    """

    def __init__(self):
        self.meta: ToolMeta = {
            "name": "mineru_ocr",
            "description": (
                "解析 PDF、图片或 Office 文档并返回 Markdown 内容。"
                "Office 文档会先转换为 PDF，再调用 OCR 服务。"
            ),
            "parameters": {
                "file": {
                    "type": "string",
                    "description": "需要解析的文档文件。",
                    "default": "",
                    "required": False,
                },
                "mineru_host": {
                    "type": "string",
                    "description": "OCR 服务 IP 或域名，例如 127.0.0.1。",
                    "default": "",
                    "required": False,
                },
                "mineru_port": {
                    "type": "string",
                    "description": "OCR 服务端口，例如 8005。",
                    "default": "",
                    "required": False,
                },
            },
        }
        super().__init__()
        self.file = {}
        self.mineru_host = ""
        self.mineru_port = ""
        self.mineru_url = ""
        self.lang = "ch"
        self.outputs = {
            "markdown_content": {"value": "", "type": "string"},
        }

    def check(self):
        pass

    def get_input_form(self) -> dict[str, dict]:
        return {
            "file": {
                "name": "文档",
                "type": "file",
            },
            "mineru_host": {
                "name": "OCR 服务 IP/域名",
                "type": "line",
                "placeholder": "127.0.0.1",
            },
            "mineru_port": {
                "name": "OCR 服务端口",
                "type": "line",
                "placeholder": "8005",
            },
        }


class MinerUOCR(ToolBase, ABC):
    component_name = "MinerUOCR"

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 30 * 60)))
    def _invoke(self, **kwargs):
        if self.check_if_canceled("OCR 识别处理"):
            return

        filename, blob = self._pick_file(kwargs)
        mineru_url = self._build_mineru_url(
            kwargs.get("mineru_url") or getattr(self._param, "mineru_url", ""),
            kwargs.get("mineru_host") or getattr(self._param, "mineru_host", ""),
            kwargs.get("mineru_port") or getattr(self._param, "mineru_port", ""),
        )
        lang = self._normalize_lang(kwargs.get("lang") or getattr(self._param, "lang", "ch"))

        markdown = self._parse_to_markdown(filename, blob, mineru_url, lang)

        if self.check_if_canceled("OCR 识别处理"):
            return

        self.set_output("markdown_content", markdown)
        logging.info("OCR 识别已解析 %s，Markdown 字符数：%d", filename, len(markdown))
        return markdown

    def _pick_file(self, kwargs: dict[str, Any]) -> tuple[str, bytes]:
        last_error: Exception | None = None
        for value in (
            getattr(self._param, "file", None),
            kwargs.get("file"),
            self.get_input("file"),
            self._canvas.get_variable_value("sys.files") if hasattr(self._canvas, "get_variable_value") else None,
        ):
            if self._has_file_value(value):
                try:
                    return self._load_file(value)
                except Exception as exc:
                    last_error = exc
        if last_error:
            raise last_error
        raise RuntimeError("OCR 识别文件为空。")

    def _has_file_value(self, value: Any) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, list):
            return any(self._has_file_value(item) for item in value)
        if isinstance(value, dict):
            return any(value.get(key) for key in ("id", "value", "path", "content", "data"))
        return True

    def _load_file(self, value: Any) -> tuple[str, bytes]:
        if isinstance(value, list):
            for item in value:
                if self._has_file_value(item):
                    return self._load_file(item)
            raise RuntimeError("OCR 识别文件列表为空。")

        if isinstance(value, dict):
            nested_value = value.get("value")
            if isinstance(nested_value, dict):
                return self._load_file(nested_value)

            filename = (
                value.get("name")
                or value.get("filename")
                or (f"input.{value.get('extension')}" if value.get("extension") else "")
                or self._filename_from_mime(value.get("mime_type"))
            )
            location = value.get("id") or value.get("location") or nested_value
            if location:
                user_id = value.get("created_by") or value.get("user_id") or self._canvas.get_tenant_id()
                blob = FileService.get_blob(user_id, location)
                if not blob:
                    raise RuntimeError(f"OCR 识别无法读取上传文件：{filename or location}")
                return filename or str(location), blob

            content = value.get("content") or value.get("data")
            if content:
                return filename or "input", self._decode_content(content)

        if isinstance(value, str):
            if self._canvas.is_reff(value):
                return self._load_file(self._canvas.get_variable_value(value))
            text = value.strip()
            if text.startswith("data:"):
                return "input", self._decode_content(text)
            path = Path(text)
            if path.exists() and path.is_file():
                return path.name, path.read_bytes()
            try:
                blob = FileService.get_blob(self._canvas.get_tenant_id(), text)
                if blob:
                    return text, blob
            except Exception:
                pass

        if isinstance(value, bytes):
            return "input.pdf", value

        raise RuntimeError("OCR 识别仅支持上传文件、本地文件路径或文件变量。")

    def _decode_content(self, content: Any) -> bytes:
        if isinstance(content, bytes):
            return content
        if not isinstance(content, str):
            raise RuntimeError("OCR 识别不支持该文件内容类型。")
        if content.startswith("data:"):
            content = content.split(",", 1)[-1]
        return base64.b64decode(content)

    def _filename_from_mime(self, mime_type: str | None) -> str:
        ext = mimetypes.guess_extension(mime_type or "") or ".pdf"
        return f"input{ext}"

    def _normalize_mineru_url(self, raw_url: str | None) -> str:
        url = (raw_url or os.environ.get("MINERU_APISERVER", "") or "http://host.docker.internal:8005").strip()
        if not url:
            raise RuntimeError("OCR 服务地址为空。")
        if not url.startswith(("http://", "https://")):
            url = f"http://{url}"
        return url.rstrip("/")

    def _build_mineru_url(self, raw_url: str | None, host: str | None, port: str | None) -> str:
        host = (host or "").strip().rstrip("/")
        port = str(port or "").strip()

        if host:
            if host.startswith(("http://", "https://")):
                url = host
            else:
                url = f"http://{host}"

            if port:
                parsed = requests.utils.urlparse(url)
                if not parsed.port:
                    url = f"{url}:{port}"

            return self._normalize_mineru_url(url)

        return self._normalize_mineru_url(raw_url)

    def _normalize_lang(self, lang: str | None) -> str:
        value = (lang or "ch").strip().lower()
        return {
            "chinese": "ch",
            "zh": "ch",
            "cn": "ch",
            "english": "en",
            "japanese": "japan",
            "ja": "japan",
            "korean": "korean",
            "ko": "korean",
        }.get(value, value or "ch")

    def _parse_to_markdown(self, filename: str, blob: bytes, mineru_url: str, lang: str) -> str:
        doc_type = filename_type(filename)
        suffix = Path(filename).suffix.lstrip(".").lower()

        if doc_type == FileType.PDF.value:
            return self._parse_pdf_to_markdown(filename, read_potential_broken_pdf(blob), mineru_url, lang)

        if doc_type == FileType.VISUAL.value:
            return self._parse_image_to_markdown(filename, blob, mineru_url, lang)

        if doc_type == FileType.DOC.value:
            if not suffix:
                raise RuntimeError("Cannot convert document without file extension to PDF.")
            from rag.app.naive import convert_office_binary_to_pdf

            pdf_blob = convert_office_binary_to_pdf(blob, suffix)
            pdf_name = f"{Path(filename).stem}.pdf"
            return self._parse_pdf_to_markdown(pdf_name, pdf_blob, mineru_url, lang)

        raise RuntimeError(f"OCR 识别不支持该文件类型：{filename}")

    def _parse_pdf_to_markdown(self, filename: str, blob: bytes, mineru_url: str, lang: str) -> str:
        return self._call_mineru_for_markdown(filename, blob, "application/pdf", mineru_url, lang)

    def _parse_image_to_markdown(self, filename: str, blob: bytes, mineru_url: str, lang: str) -> str:
        mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        upload_name = filename
        upload_blob = blob

        if mime_type not in {"image/jpeg", "image/png", "image/bmp"}:
            try:
                image = Image.open(io.BytesIO(blob))
                buffer = io.BytesIO()
                image.convert("RGB").save(buffer, format="PNG")
                upload_blob = buffer.getvalue()
                upload_name = f"{Path(filename).stem}.png"
                mime_type = "image/png"
            except Exception as exc:
                logging.warning("OCR 识别图片规范化失败 %s：%s", filename, exc)

        return self._call_mineru_for_markdown(upload_name, upload_blob, mime_type, mineru_url, lang)

    def _call_mineru_for_markdown(
        self,
        filename: str,
        blob: bytes,
        mime_type: str,
        mineru_url: str,
        lang: str,
    ) -> str:
        parser = MinerUParser(
            mineru_path=os.environ.get("MINERU_EXECUTABLE", "mineru"),
            mineru_api=mineru_url,
        )
        stem = Path(filename).stem.replace(" ", "") or "input"

        with tempfile.TemporaryDirectory(prefix="agent-mineru-ocr-") as tmpdir:
            tmp_path = Path(tmpdir)
            zip_path = tmp_path / "output.zip"
            output_dir = tmp_path / "output"
            output_path = output_dir / stem
            output_path.mkdir(parents=True, exist_ok=True)

            response = requests.post(
                f"{mineru_url}/file_parse",
                files={"files": (f"{stem}{Path(filename).suffix}", blob, mime_type)},
                data={
                    "output_dir": "./output",
                    "lang_list": lang,
                    "backend": "pipeline",
                    "parse_method": "auto",
                    "formula_enable": True,
                    "table_enable": True,
                    "return_md": True,
                    "return_middle_json": True,
                    "return_model_output": True,
                    "return_content_list": True,
                    "return_images": False,
                    "response_format_zip": True,
                    "start_page_id": 0,
                    "end_page_id": 99999,
                },
                headers={"Accept": "application/json"},
                timeout=1800,
            )
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "")
            if "zip" not in content_type.lower():
                raise RuntimeError(f"OCR 服务未返回 ZIP 结果：{content_type}")

            zip_path.write_bytes(response.content)
            parser._extract_zip_no_root(str(zip_path), str(output_path))

            markdown = parser._sanitize_markdown_content(
                parser._read_markdown_output(output_dir, stem, method="pipeline")
            )
            if markdown:
                return markdown

            outputs = parser._read_output(output_dir, stem, method="pipeline", backend="pipeline")
            sections = parser._transfer_to_sections(outputs, "raw")
            markdown = self._sections_to_markdown(sections)
            if markdown:
                return markdown

        raise RuntimeError("OCR 服务未返回 Markdown 内容。")

    def _sections_to_markdown(self, sections: list[Any]) -> str:
        texts = []
        for section in sections:
            if isinstance(section, (list, tuple)):
                text = str(section[0] or "")
            else:
                text = str(section or "")
            text = RAGFlowPdfParser.remove_tag(text).strip()
            if text:
                texts.append(text)
        return "\n\n".join(texts).strip()

    def thoughts(self) -> str:
        return "正在解析文档并返回 Markdown 内容。"
