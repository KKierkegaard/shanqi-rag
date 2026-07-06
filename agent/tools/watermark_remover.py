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
import logging
import json
import mimetypes
import os
import uuid
from abc import ABC
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

from agent.tools.base import ToolParamBase, ToolMeta, ToolBase
from api.db.services.file_service import FileService
from common.connection_utils import timeout


class WatermarkRemoverParam(ToolParamBase):
    """
    图片去水印组件参数。
    """

    def __init__(self):
        self.meta: ToolMeta = {
            "name": "watermark_remover",
            "description": "图片去水印工具。输入图片后调用外部去水印服务，并返回处理后图片的下载地址。",
            "parameters": {
                "image": {
                    "type": "string",
                    "description": "需要处理的图片文件，可以是上传文件、文件路径或 base64 图片。",
                    "default": "",
                    "required": True
                },
                "api_host": {
                    "type": "string",
                    "description": "去水印服务 IP 或域名。",
                    "default": "",
                    "required": False
                },
                "api_port": {
                    "type": "string",
                    "description": "去水印服务端口。",
                    "default": "",
                    "required": False
                },
                "timeout": {
                    "type": "number",
                    "description": "请求超时时间，单位为秒。",
                    "default": 120,
                    "required": False
                }
            }
        }
        super().__init__()
        # 定义输出字段
        self.outputs = {
            "download_url": {"value": "", "type": "string"},
            "file_url": {"value": "", "type": "string"},
            "image_url": {"value": "", "type": "string"},
        }

    def check(self):
        pass

    def get_input_form(self) -> dict[str, dict]:
        return {
            "image": {
                "name": "Image",
                "type": "file"
            },
            "api_host": {
                "name": "Host/IP",
                "type": "line"
            },
            "api_port": {
                "name": "Port",
                "type": "line"
            }
        }


class WatermarkRemover(ToolBase, ABC):
    component_name = "WatermarkRemover"

    def __init__(self, canvas, component_id, param: WatermarkRemoverParam):
        super().__init__(canvas, component_id, param)

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 120)))
    def _invoke(self, **kwargs):
        if self.check_if_canceled("Watermark removal processing"):
            return

        self._normalize_public_outputs()

        api_url = self._build_api_url(
            kwargs.get("api_url") or getattr(self._param, "api_url", ""),
            kwargs.get("api_host") or getattr(self._param, "api_host", ""),
            kwargs.get("api_port") or getattr(self._param, "api_port", ""),
        )
        if not api_url:
            message = "去水印服务地址为空。请填写去水印服务的 IP/域名和端口后再运行。"
            self._set_download_outputs("")
            return message

        image_value = kwargs.get("image") or getattr(self._param, "image", None) or self.get_input("image")
        if not self._has_image_value(image_value):
            error_msg = "Image is empty"
            self.set_output("_ERROR", error_msg)
            self._set_download_outputs("")
            return error_msg

        try:
            image_name, image_blob, mime_type = self._load_image(image_value)
            processed_url = self._remove_watermark(
                api_url=api_url,
                timeout_seconds=self._normalize_timeout(kwargs.get("timeout") or getattr(self._param, "timeout", 120)),
                image_name=image_name,
                image_blob=image_blob,
                mime_type=mime_type,
            )
            
            if self.check_if_canceled("Watermark removal processing"):
                return

            self._set_download_outputs(processed_url)
            
            logging.info(f"WatermarkRemover: processed image URL = '{processed_url}'")
            
            return f"图片已处理完成，download_url={processed_url}"

        except Exception as e:
            logging.exception(f"Error in watermark removal: {e}")
            error_msg = f"Watermark removal failed: {str(e)}"
            self.set_output("_ERROR", error_msg)
            self._set_download_outputs("")
            return error_msg

    def _remove_watermark(
        self,
        *,
        api_url: str,
        timeout_seconds: int,
        image_name: str,
        image_blob: bytes,
        mime_type: str,
    ) -> str:
        response = requests.post(
            api_url,
            files={"image": (image_name, image_blob, mime_type)},
            timeout=timeout_seconds,
        )
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")
        if content_type.lower().startswith("image/"):
            return self._save_processed_image(response.content, content_type)

        try:
            payload = response.json()
        except Exception as exc:
            raise RuntimeError(
                f"Watermark API did not return JSON or image content. Content-Type: {content_type}"
            ) from exc

        url = self._extract_url(payload, "data.url")
        if not url:
            raise RuntimeError(
                "Cannot find processed image URL in API response."
            )
        return self._save_remote_image(urljoin(api_url, str(url)), timeout_seconds)

    def _has_image_value(self, value) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, list):
            return any(self._has_image_value(item) for item in value)
        if isinstance(value, dict):
            return any(value.get(key) for key in ("id", "value", "path", "content", "data"))
        return True

    def _load_image(self, value) -> tuple[str, bytes, str]:
        if isinstance(value, list):
            for item in value:
                if self._has_image_value(item):
                    return self._load_image(item)
            raise RuntimeError("Image file list is empty.")

        if isinstance(value, dict):
            nested_value = value.get("value")
            if isinstance(nested_value, dict):
                return self._load_image(nested_value)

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
                    raise RuntimeError(f"Cannot read uploaded image: {filename or location}")
                return filename or str(location), blob, self._guess_mime_type(filename, value.get("mime_type"))

            content = value.get("content") or value.get("data")
            if content:
                return filename or "input.png", self._decode_content(content), self._guess_mime_type(filename, value.get("mime_type"))

        if isinstance(value, str):
            if self._canvas.is_reff(value):
                return self._load_image(self._canvas.get_variable_value(value))
            text = value.strip()
            path = Path(text)
            if path.exists() and path.is_file():
                return path.name, path.read_bytes(), self._guess_mime_type(path.name, None)
            try:
                blob = FileService.get_blob(self._canvas.get_tenant_id(), text)
                if blob:
                    return text, blob, self._guess_mime_type(text, None)
            except Exception:
                pass

        if isinstance(value, bytes):
            return "input.png", value, "image/png"

        raise RuntimeError("Watermark remover only supports uploaded images, local file paths, or file variables.")

    def _resolve_text(self, value) -> str:
        if value is None:
            return ""
        if isinstance(value, str) and self._canvas.is_reff(value):
            value = self._canvas.get_variable_value(value)
        return str(value or "").strip()

    def _build_api_url(self, api_url, api_host, api_port) -> str:
        legacy_url = self._resolve_text(api_url)
        if legacy_url:
            return legacy_url

        host = self._resolve_text(api_host).rstrip("/")
        port = self._resolve_text(api_port)
        if not host or not port:
            return ""

        if "://" not in host:
            host = f"http://{host}"

        parsed = urlparse(host)
        if not parsed.hostname:
            return ""
        if parsed.port is None:
            netloc = parsed.hostname
            if parsed.username:
                netloc = f"{parsed.username}@{netloc}"
            netloc = f"{netloc}:{port}"
            host = parsed._replace(netloc=netloc).geturl()

        return urljoin(host.rstrip("/") + "/", "api/remove-watermark")

    def _parse_json_object(self, value, label: str) -> dict:
        if value is None or value == "":
            return {}
        if isinstance(value, str) and self._canvas.is_reff(value):
            value = self._canvas.get_variable_value(value)
        if isinstance(value, dict):
            return value
        try:
            parsed = json.loads(str(value))
        except Exception as exc:
            raise RuntimeError(f"Invalid {label} JSON.") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError(f"{label.capitalize()} must be a JSON object.")
        return parsed

    def _normalize_timeout(self, value) -> int:
        try:
            return max(1, int(value))
        except Exception:
            return 120

    def _extract_url(self, payload, response_url_path: str):
        for path in [response_url_path, "data.url", "data.image_url", "url", "image_url", "result.url", "result.image_url"]:
            value = self._get_by_path(payload, path)
            if value:
                return value
        return ""

    def _get_by_path(self, payload, path: str):
        cur = payload
        for part in [x for x in str(path or "").split(".") if x]:
            if isinstance(cur, dict):
                cur = cur.get(part)
            elif isinstance(cur, list) and part.isdigit():
                cur = cur[int(part)]
            else:
                return None
        return cur

    def _save_processed_image(self, blob: bytes, mime_type: str) -> str:
        tenant_id = self._canvas.get_tenant_id()
        ext = mimetypes.guess_extension(mime_type) or ".png"
        file_id = f"watermark_removed_{uuid.uuid4().hex[:12]}{ext}"
        FileService.put_blob(tenant_id, file_id, blob)
        return self._download_url(file_id, tenant_id)

    def _save_remote_image(self, image_url: str, timeout_seconds: int) -> str:
        response = requests.get(image_url, timeout=timeout_seconds)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if not content_type.startswith("image/"):
            content_type = mimetypes.guess_type(image_url)[0] or "image/png"
        return self._save_processed_image(response.content, content_type)

    def _download_url(self, file_id: str, tenant_id: str) -> str:
        return f"/v1/canvas/download?id={file_id}&created_by={tenant_id}&download=1"

    def _set_download_outputs(self, url: str) -> None:
        self.set_output("download_url", url)
        self.set_output("file_url", url)
        self.set_output("image_url", url)

    def _decode_content(self, content) -> bytes:
        import base64

        if isinstance(content, bytes):
            return content
        if not isinstance(content, str):
            raise RuntimeError("Unsupported image content type.")
        if content.startswith("data:"):
            content = content.split(",", 1)[-1]
        return base64.b64decode(content)

    def _filename_from_mime(self, mime_type: str | None) -> str:
        ext = mimetypes.guess_extension(mime_type or "") or ".png"
        return f"input{ext}"

    def _guess_mime_type(self, filename: str | None, fallback: str | None) -> str:
        return fallback or mimetypes.guess_type(filename or "")[0] or "application/octet-stream"

    def _normalize_public_outputs(self):
        system_outputs = {
            k: v for k, v in self._param.outputs.items() if k.startswith("_") and k != "_ERROR"
        }
        system_outputs["download_url"] = {"value": "", "type": "string"}
        system_outputs["file_url"] = {"value": "", "type": "string"}
        system_outputs["image_url"] = {"value": "", "type": "string"}
        self._param.outputs = system_outputs

    def thoughts(self) -> str:
        return f"""
Image: {self.get_input().get("image", "-_-!")}
Removing watermark from the image and generating processed image URL.
        """
