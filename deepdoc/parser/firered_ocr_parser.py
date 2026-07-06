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
import logging
import os
import tempfile
import time
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlsplit, urlunsplit

import requests
from strenum import StrEnum

from deepdoc.parser.pdf_parser import RAGFlowPdfParser
from common.config_utils import get_base_config


class FireredContentType(StrEnum):
    TEXT = "text"
    TABLE = "table"
    IMAGE = "image"


TIMEOUT_LIKE_STATUS_CODES = {408, 504, 524, 598, 599}


def _read_float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _read_optional_timeout_env(name: str, default: Optional[float] = None) -> Optional[float]:
    raw = os.environ.get(name)
    if raw is None:
        return default
    raw = str(raw).strip().lower()
    if raw in {"", "0", "-1", "none", "null"}:
        return None
    try:
        value = float(raw)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return default


def get_firered_ocr_api() -> str:
    """Get the Firered OCR API URL from settings or environment."""
    try:
        from common import settings
        if settings.FIRERED_OCR_SERVICE:
            host = settings.FIRERED_OCR_SERVICE.get("host", "127.0.0.1")
            port = settings.FIRERED_OCR_SERVICE.get("port", 7003)
            endpoint = settings.FIRERED_OCR_SERVICE.get("endpoint", "/ocr")
            return f"http://{host}:{port}{endpoint}"
    except Exception:
        pass
    
    # Fallback to environment variables or default
    host = os.environ.get("FIRERED_OCR_HOST", "127.0.0.1")
    port = os.environ.get("FIRERED_OCR_PORT", "7003")
    endpoint = os.environ.get("FIRERED_OCR_ENDPOINT", "/ocr")
    return f"http://{host}:{port}{endpoint}"


def get_firered_ocr_api_candidates() -> list[str]:
    candidates: list[str] = []

    def add_candidate(host: Optional[str], port: Optional[int | str], endpoint: Optional[str]) -> None:
        if not host or not port:
            return
        endpoint = endpoint or "/ocr"
        url = f"http://{host}:{port}{endpoint}".rstrip("/")
        if url not in candidates:
            candidates.append(url)

    try:
        from common import settings

        if settings.FIRERED_OCR_SERVICE:
            add_candidate(
                settings.FIRERED_OCR_SERVICE.get("host"),
                settings.FIRERED_OCR_SERVICE.get("port"),
                settings.FIRERED_OCR_SERVICE.get("endpoint"),
            )
    except Exception:
        pass

    conf = get_base_config("firered_ocr", {}) or {}
    add_candidate(
        conf.get("host", "127.0.0.1"),
        conf.get("port", 7003),
        conf.get("endpoint", "/ocr"),
    )

    add_candidate(
        os.environ.get("FIRERED_OCR_HOST", "127.0.0.1"),
        os.environ.get("FIRERED_OCR_PORT", "7003"),
        os.environ.get("FIRERED_OCR_ENDPOINT", "/ocr"),
    )

    if not candidates:
        candidates.append(get_firered_ocr_api().rstrip("/"))

    return candidates


class FireredOcrParser(RAGFlowPdfParser):
    """Parser using Firered OCR service for document parsing.
    
    Supports: pdf, docx, doc, pptx, ppt, xlsx, xls, png, jpg, jpeg, tiff
    Returns markdown content via OCR service at configured endpoint.
    """
    
    def __init__(self, ocr_api: Optional[str] = None):
        if ocr_api is None:
            self.ocr_api_candidates = get_firered_ocr_api_candidates()
        else:
            self.ocr_api_candidates = [ocr_api.rstrip("/")]
        self.ocr_api = self.ocr_api_candidates[0]
        self.connect_timeout = _read_float_env("FIRERED_OCR_CONNECT_TIMEOUT", 10.0)
        self.read_timeout = _read_optional_timeout_env("FIRERED_OCR_READ_TIMEOUT", 600.0)
        self.max_wait_seconds = _read_float_env("FIRERED_OCR_MAX_WAIT_SECONDS", 600.0)
        self.timeout_retry_interval = _read_float_env("FIRERED_OCR_TIMEOUT_RETRY_INTERVAL", 5.0)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.outlines = []

    def _get_request_timeout(self) -> tuple[float, Optional[float]]:
        return self.connect_timeout, self.read_timeout

    def _get_health_api(self) -> str:
        return self._get_health_api_for(self.ocr_api)

    def _is_service_available(self, timeout: int = 5) -> bool:
        """Check if the OCR service is available."""
        for candidate in self.ocr_api_candidates:
            health_api = self._get_health_api_for(candidate)
            check_targets = [
                ("GET", health_api, {200}),
                ("HEAD", health_api, {200, 405}),
                ("HEAD", candidate, {200, 202, 204, 400, 401, 403, 405, 415, 422}),
                ("GET", candidate, {200, 202, 204, 400, 401, 403, 405, 415, 422}),
            ]

            for method, url, accepted_codes in check_targets:
                try:
                    response = requests.request(method, url, timeout=timeout)
                    if response.status_code in accepted_codes:
                        if self.ocr_api != candidate:
                            self.logger.warning(
                                "Firered OCR switched from %s to available endpoint %s",
                                self.ocr_api,
                                candidate,
                            )
                        self.ocr_api = candidate
                        return True
                except Exception as exc:
                    self.logger.debug("Firered OCR availability check failed: %s %s -> %s", method, url, exc)
        return False

    def _get_health_api_for(self, api_url: str) -> str:
        parts = urlsplit(api_url)
        return urlunsplit((parts.scheme, parts.netloc, "/health", parts.query, parts.fragment))

    def _call_ocr_service(self, file_content: bytes, filename: str, callback: Optional[Callable] = None) -> str:
        """Call the OCR service to extract markdown content."""
        result = self._call_ocr_service_result(file_content, filename, callback)
        return self._extract_markdown(result)

    def _call_ocr_service_result(self, file_content: bytes, filename: str, callback: Optional[Callable] = None) -> Any:
        """Call the OCR service and return raw response payload."""
        if callback:
            callback(0.1, "[FireredOCR] Uploading file to OCR service...")
        
        if callback:
            callback(0.2, "[FireredOCR] Waiting for OCR response...")

        attempt = 0
        start_time = time.monotonic()
        while True:
            attempt += 1
            files = {"file": (filename, file_content)}

            try:
                response = requests.post(
                    self.ocr_api,
                    files=files,
                    timeout=self._get_request_timeout(),
                )
                if response.status_code in TIMEOUT_LIKE_STATUS_CODES:
                    elapsed = time.monotonic() - start_time
                    if elapsed >= self.max_wait_seconds:
                        raise RuntimeError(
                            f"[FireredOCR] OCR service timed out after waiting {int(self.max_wait_seconds)} seconds."
                        )
                    msg = (
                        f"[FireredOCR] OCR service returned timeout-like status "
                        f"{response.status_code}, keep waiting and retrying..."
                    )
                    self.logger.warning("%s file=%s attempt=%s", msg, filename, attempt)
                    if callback:
                        callback(0.2, msg)
                    time.sleep(min(self.timeout_retry_interval, max(self.max_wait_seconds - elapsed, 0.0)))
                    continue

                response.raise_for_status()
                try:
                    result = response.json()
                except ValueError:
                    result = response.text

                if callback:
                    callback(0.9, "[FireredOCR] Processing complete.")

                return result
            except requests.exceptions.Timeout as exc:
                elapsed = time.monotonic() - start_time
                if elapsed >= self.max_wait_seconds:
                    raise RuntimeError(
                        f"[FireredOCR] OCR service timed out after waiting {int(self.max_wait_seconds)} seconds."
                    ) from exc
                msg = "[FireredOCR] OCR response timed out, keep current task waiting and retrying..."
                self.logger.warning("%s file=%s attempt=%s error=%s", msg, filename, attempt, exc)
                if callback:
                    callback(0.2, msg)
                time.sleep(min(self.timeout_retry_interval, max(self.max_wait_seconds - elapsed, 0.0)))
            except requests.exceptions.RequestException as e:
                response = getattr(e, "response", None)
                response_detail = ""
                if response is not None:
                    try:
                        body = (response.text or "")[:500]
                    except Exception:
                        body = ""
                    if body:
                        response_detail = f" Response body: {body}"
                raise RuntimeError(f"[FireredOCR] Failed to call OCR service: {str(e)}.{response_detail}")

    def _extract_markdown(self, result: Any) -> str:
        """Normalize supported Firered OCR response shapes to markdown text."""
        if isinstance(result, str):
            return result
        if not isinstance(result, dict):
            return ""

        for key in ("markdown", "md", "content", "text"):
            value = result.get(key)
            if isinstance(value, str):
                return value

        for key in ("data", "result"):
            value = result.get(key)
            if isinstance(value, str):
                return value
            if isinstance(value, dict):
                markdown = self._extract_markdown(value)
                if markdown:
                    return markdown

        return ""

    def _parse_excel(self, file_content: bytes, filename: str, callback: Optional[Callable] = None) -> str:
        """Parse Excel files using Python directly (not OCR)."""
        from deepdoc.parser.excel_parser import RAGFlowExcelParser
        
        if callback:
            callback(0.3, "[FireredOCR] Parsing Excel file...")
        
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(file_content)
            tmp_path = tmp.name
        
        try:
            parser = RAGFlowExcelParser()
            result = parser.extract(tmp_path)
            return result
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    def _content_to_sections(self, content: str, filename: str) -> list[tuple]:
        """Fallback: convert markdown content to pseudo page-1 sections with position tags."""
        sections = []
        if not content:
            return sections
        
        lines = content.split("\n")
        for i, line in enumerate(lines):
            line = line.strip()
            if line:
                top = float(i * 24)
                bottom = top + 20.0
                tag = f"@@1\t0.0\t1000.0\t{top:.1f}\t{bottom:.1f}##"
                sections.append((line + tag, ""))

        return sections

    def _pages_to_sections(self, pages: list[dict[str, Any]]) -> list[tuple[str, str]]:
        sections: list[tuple[str, str]] = []
        for page in pages or []:
            page_num = int(page.get("page", 1))
            content = str(page.get("markdown", "") or "")
            if not content.strip():
                continue
            for line_no, line in enumerate(content.splitlines(), start=1):
                line = line.strip()
                if not line:
                    continue
                top = float((line_no - 1) * 24)
                bottom = top + 20.0
                tag = f"@@{page_num}\t0.0\t1000.0\t{top:.1f}\t{bottom:.1f}##"
                sections.append((line + tag, ""))
        return sections

    def _extract_pages(self, result: Any) -> list[dict[str, Any]]:
        if not isinstance(result, dict):
            return []

        pages = result.get("pages")
        if isinstance(pages, list):
            normalized_pages = []
            for item in pages:
                if not isinstance(item, dict):
                    continue
                markdown = item.get("markdown")
                page_num = item.get("page")
                if markdown is None or page_num is None:
                    continue
                normalized_pages.append(
                    {
                        "page": int(page_num),
                        "markdown": str(markdown),
                    }
                )
            if normalized_pages:
                return normalized_pages

        for key in ("data", "result"):
            value = result.get(key)
            if isinstance(value, dict):
                nested_pages = self._extract_pages(value)
                if nested_pages:
                    return nested_pages

        return []

    def crop(self, text, ZM=3, need_position=False):
        if getattr(self, "page_images", None):
            return super().crop(text, ZM=ZM, need_position=need_position)

        poss = self.extract_positions(text)
        positions = []
        for pns, left, right, top, bottom in poss:
            if not pns:
                continue
            positions.append((pns[0], left, right, top, bottom))

        if need_position:
            return None, positions or None
        return None

    def parse_pdf(
        self,
        filepath: str | Path,
        binary: BytesIO | bytes,
        callback: Optional[Callable] = None,
        *,
        output_dir: Optional[str] = None,
        lang: Optional[str] = None,
        parse_method: str = "raw",
        **kwargs
    ) -> tuple:
        """Parse PDF using Firered OCR service."""
        # Check service availability
        if not self._is_service_available():
            raise RuntimeError(
                f"[FireredOCR] OCR service is not available at {self.ocr_api}. "
                "Please ensure the Firered OCR service is running at the configured endpoint."
            )
        
        # Get file content
        if binary:
            if isinstance(binary, bytes):
                file_content = binary
            else:
                file_content = binary.read()
        else:
            with open(filepath, "rb") as f:
                file_content = f.read()
        
        filename = Path(filepath).name if isinstance(filepath, (str, Path)) else "document.pdf"
        
        # Call OCR service
        result = self._call_ocr_service_result(file_content, filename, callback)
        pages = self._extract_pages(result)
        if pages:
            sections = self._pages_to_sections(pages)
        else:
            markdown_content = self._extract_markdown(result)
            sections = self._content_to_sections(markdown_content, filename)
        
        return sections, [], []

    def parse(
        self,
        filename: str,
        binary: BytesIO | bytes,
        callback: Optional[Callable] = None,
        **kwargs
    ) -> str:
        """Parse document using Firered OCR service and return markdown text."""
        # Check service availability
        if not self._is_service_available():
            raise RuntimeError(
                f"[FireredOCR] OCR service is not available at {self.ocr_api}. "
                "Please ensure the Firered OCR service is running at the configured endpoint."
            )
        
        # Get file content
        if isinstance(binary, bytes):
            file_content = binary
        else:
            file_content = binary.read()

        markdown_content = self._call_ocr_service(file_content, filename, callback)
        return markdown_content


if __name__ == "__main__":
    import sys
    
    parser = FireredOcrParser()
    
    if parser._is_service_available():
        print("Firered OCR service is available")
        
        # Test with a file
        if len(sys.argv) > 1:
            filepath = sys.argv[1]
            print(f"Parsing: {filepath}")
            with open(filepath, "rb") as f:
                content = parser.parse(filepath, f.read())
            print(content)
    else:
        print("Firered OCR service is NOT available")
