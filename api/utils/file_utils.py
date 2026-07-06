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


# Standard library imports
import base64
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from io import BytesIO

import pdfplumber
from PIL import Image

# Local imports
from api.constants import IMG_BASE64_PREFIX
from api.db import FileType

LOCK_KEY_pdfplumber = "global_shared_lock_pdfplumber"
if LOCK_KEY_pdfplumber not in sys.modules:
    sys.modules[LOCK_KEY_pdfplumber] = threading.Lock()


SUPPORTED_UPLOAD_TYPES = {
    ".pdf", ".doc", ".docx",
    ".ppt", ".pptx",
    ".xls", ".xlsx", ".csv",
    ".txt", ".md",
    ".jpg", ".jpeg", ".bmp", ".png", ".tif", ".tiff", ".webp", ".gif",
}

SUPPORTED_UPLOAD_MIME = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/csv",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
    "text/markdown",
    "image/jpeg",
    "image/bmp",
    "image/png",
    "image/tiff",
    "image/webp",
    "image/gif",
}

MAX_UPLOAD_COUNT = 20


def filename_type(filename):
    filename = filename.lower()
    if re.match(r".*\.pdf$", filename):
        return FileType.PDF.value

    if re.match(r".*\.(doc|docx|ppt|pptx|xls|xlsx|csv|txt|md)$", filename):
        return FileType.DOC.value

    if re.match(r".*\.(jpg|jpeg|bmp|png|tif|tiff|webp|gif)$", filename):
        return FileType.VISUAL.value

    return FileType.OTHER.value


def validate_upload_files(files: list) -> tuple[bool, str]:
    """Check that all files are supported types and count does not exceed the limit.

    Returns (ok, message).
    """
    if not files:
        return False, "No file provided."

    if len(files) > MAX_UPLOAD_COUNT:
        return False, f"最多上传 {MAX_UPLOAD_COUNT} 个文件，当前选择了 {len(files)} 个。"

    unsupported = []
    for f in files:
        # Quart/Werkzeug 上传对象：filename 为客户端原始文件名；name 为表单字段名（常为 "file"），误用会导致误判类型
        fname = getattr(f, "filename", None) or ""
        ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in SUPPORTED_UPLOAD_TYPES:
            unsupported.append(fname or getattr(f, "name", "unknown"))

    if unsupported:
        names = ", ".join(unsupported[:5])
        if len(unsupported) > 5:
            names += f" 等（共 {len(unsupported)} 个）"
        return False, f"不支持的文件类型：{names}。支持的类型：PDF、Word（.doc/.docx）、PowerPoint（.ppt/.pptx）、Excel（.xls/.xlsx/.csv）、文本（.txt/.md）、图片（.jpg/.jpeg/.bmp/.png/.tif/.tiff/.webp/.gif）"

    return True, ""


def thumbnail_img(filename, blob):
    """
    MySQL LongText max length is 65535
    """
    filename = filename.lower()
    if re.match(r".*\.pdf$", filename):
        with sys.modules[LOCK_KEY_pdfplumber]:
            pdf = pdfplumber.open(BytesIO(blob))

            buffered = BytesIO()
            resolution = 32
            img = None
            for _ in range(10):
                # https://github.com/jsvine/pdfplumber?tab=readme-ov-file#creating-a-pageimage-with-to_image
                pdf.pages[0].to_image(resolution=resolution).annotated.save(buffered, format="png")
                img = buffered.getvalue()
                if len(img) >= 64000 and resolution >= 2:
                    resolution = resolution / 2
                    buffered = BytesIO()
                else:
                    break
        pdf.close()
        return img

    elif re.match(r".*\.(ppt|pptx)$", filename):
        try:
            import subprocess, base64, tempfile
            worker = __file__.replace("file_utils.py", "_pptx_thumbnail_worker.py")
            with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as f:
                f.write(blob)
                f.flush()
                tmp_path = f.name
            try:
                result = subprocess.run(
                    [sys.executable, worker],
                    input=base64.b64encode(blob),
                    capture_output=True, timeout=30
                )
                if result.returncode == 0:
                    return base64.b64decode(result.stdout)
            finally:
                import os; os.unlink(tmp_path)
        except Exception:
            pass

    elif re.match(r".*\.(jpg|jpeg|bmp|png|tif|tiff|webp|gif)$", filename):
        image = Image.open(BytesIO(blob))
        image.thumbnail((30, 30))
        buffered = BytesIO()
        image.save(buffered, format="png")
        return buffered.getvalue()

    return None


def thumbnail(filename, blob):
    img = thumbnail_img(filename, blob)
    if img is not None:
        return IMG_BASE64_PREFIX + base64.b64encode(img).decode("utf-8")
    else:
        return ""


def repair_pdf_with_ghostscript(input_bytes):
    if shutil.which("gs") is None:
        return input_bytes

    with tempfile.NamedTemporaryFile(suffix=".pdf") as temp_in, tempfile.NamedTemporaryFile(suffix=".pdf") as temp_out:
        temp_in.write(input_bytes)
        temp_in.flush()

        cmd = [
            "gs",
            "-o",
            temp_out.name,
            "-sDEVICE=pdfwrite",
            "-dPDFSETTINGS=/prepress",
            temp_in.name,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                return input_bytes
        except Exception:
            return input_bytes

        temp_out.seek(0)
        repaired_bytes = temp_out.read()

    return repaired_bytes


def read_potential_broken_pdf(blob):
    def try_open(blob):
        try:
            with pdfplumber.open(BytesIO(blob)) as pdf:
                if pdf.pages:
                    return True
        except Exception:
            return False
        return False

    if try_open(blob):
        return blob

    repaired = repair_pdf_with_ghostscript(blob)
    if try_open(repaired):
        return repaired

    return blob


def sanitize_path(raw_path: str | None) -> str:
    """Normalize and sanitize a user-provided path segment.

    - Converts backslashes to forward slashes
    - Strips leading/trailing slashes
    - Removes '.' and '..' segments
    - Restricts characters to A-Za-z0-9, underscore, dash, and '/'
    """
    if not raw_path:
        return ""
    backslash_re = re.compile(r"[\\]+")
    unsafe_re = re.compile(r"[^A-Za-z0-9_\-/]")
    normalized = backslash_re.sub("/", raw_path)
    normalized = normalized.strip("/")
    parts = [seg for seg in normalized.split("/") if seg and seg not in (".", "..")]
    sanitized = "/".join(parts)
    sanitized = unsafe_re.sub("", sanitized)
    return sanitized


def _looks_like_expected_file_bytes(filename: str, blob: bytes) -> bool:
    name = filename.lower()
    if re.search(r"\.(docx|pptx|xlsx)$", name):
        return blob.startswith(b"PK")
    if re.search(r"\.(doc|xls|ppt)$", name):
        return blob.startswith(b"\xd0\xcf\x11\xe0")
    if name.endswith(".pdf"):
        return blob.startswith(b"%PDF")
    if re.search(r"\.(jpg|jpeg)$", name):
        return blob.startswith(b"\xff\xd8\xff")
    if name.endswith(".png"):
        return blob.startswith(b"\x89PNG\r\n\x1a\n")
    if name.endswith(".bmp"):
        return blob.startswith(b"BM")
    if re.search(r"\.(tif|tiff)$", name):
        return blob.startswith((b"II*\x00", b"MM\x00*"))
    if name.endswith(".webp"):
        return blob.startswith(b"RIFF") and blob[8:12] == b"WEBP"
    if name.endswith(".gif"):
        return blob.startswith((b"GIF87a", b"GIF89a"))
    if re.search(r"\.(txt|md|csv)$", name):
        return True
    return True


def looks_like_expected_file_bytes(filename: str, blob: bytes) -> bool:
    return _looks_like_expected_file_bytes(filename, blob)


def _decode_decrypt_payload(response_bytes: bytes, filename: str) -> bytes:
    candidates = [response_bytes, re.sub(rb"\s+", b"", response_bytes)]
    seen = set()

    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            decoded = base64.b64decode(candidate, validate=True)
        except Exception:
            continue
        if decoded:
            logging.info(
                "Decrypt service returned base64 payload for %s (encoded=%d decoded=%d)",
                filename,
                len(response_bytes),
                len(decoded),
            )
            return decoded

    if _looks_like_expected_file_bytes(filename, response_bytes):
        logging.info(
            "Decrypt service returned raw file bytes for %s (size=%d)",
            filename,
            len(response_bytes),
        )
        return response_bytes

    head = response_bytes[:120].decode("ascii", errors="ignore")
    raise RuntimeError(
        f"Decrypt service returned payload that is neither valid base64 nor a valid {filename} file. "
        f"Response head: {head!r}"
    )


def decrypt_file(file_bytes: bytes, filename: str) -> bytes:
    """Decrypt an encrypted file using the decrypt service.

    Args:
        file_bytes: The encrypted file content
        filename: The original filename

    Returns:
        The decrypted file content.
    """
    try:
        from common import settings
        import requests

        if not settings.DECRYPT_SERVICE:
            raise RuntimeError("Decrypt service is not configured")

        host = settings.DECRYPT_SERVICE["host"]
        port = settings.DECRYPT_SERVICE["port"]
        uname = settings.DECRYPT_SERVICE["uname"]
        upwd = settings.DECRYPT_SERVICE["upwd"]
        endpoint = settings.DECRYPT_SERVICE["endpoint"]

        url = f"http://{host}:{port}{endpoint}"
        logging.info("Decrypting encrypted upload %s via %s", filename, url)

        files = {
            "file_upload": (filename, file_bytes)
        }
        data = {
            "uname": uname,
            "upwd": upwd
        }

        response = requests.post(url, files=files, data=data, timeout=60)
        if response.status_code != 200:
            raise RuntimeError(
                f"Decrypt service returned HTTP {response.status_code} for {filename}: "
                f"{response.text[:200]}"
            )

        decrypted = _decode_decrypt_payload(response.content, filename)
        if not _looks_like_expected_file_bytes(filename, decrypted):
            raise RuntimeError(
                f"Decrypt service returned content for {filename}, but the decrypted bytes do not match the expected file signature"
            )

        logging.info(
            "Encrypted upload decrypted successfully for %s (input=%d output=%d)",
            filename,
            len(file_bytes),
            len(decrypted),
        )
        return decrypted
    except Exception as exc:
        logging.exception("Decrypt file failed for %s", filename)
        raise RuntimeError(f"Decrypt file failed for {filename}: {exc}") from exc
