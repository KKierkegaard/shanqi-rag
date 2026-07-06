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
import json
import logging
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from io import BytesIO
from os import PathLike
from pathlib import Path
from queue import Empty, Queue
from typing import Any, Callable, Optional

import numpy as np
import pdfplumber
import requests
from PIL import Image
from strenum import StrEnum

from deepdoc.parser.pdf_parser import RAGFlowPdfParser

LOCK_KEY_pdfplumber = "global_shared_lock_pdfplumber"
if LOCK_KEY_pdfplumber not in sys.modules:
    sys.modules[LOCK_KEY_pdfplumber] = threading.Lock()


class MinerUContentType(StrEnum):
    IMAGE = "image"
    TABLE = "table"
    TEXT = "text"
    EQUATION = "equation"
    CODE = "code"
    LIST = "list"
    DISCARDED = "discarded"


class MinerUParser(RAGFlowPdfParser):
    def __init__(self, mineru_path: str = "mineru", mineru_api: str = "http://host.docker.internal:8005", mineru_server_url: str = ""):
        self.mineru_path = Path(mineru_path)
        self.mineru_api = mineru_api.rstrip("/")
        self.mineru_server_url = mineru_server_url.rstrip("/")
        self.using_api = False
        self.outlines = []
        self.logger = logging.getLogger(self.__class__.__name__)

    def _extract_zip_no_root(self, zip_path, extract_to, root_dir=None):
        """Extract ZIP preserving inner directory structure, stripping the outermost root.

        Handles three ZIP layout variants from MinerU:
          1. Root dir exists:        "root/file.pdf" -> "root/..."
          2. No root, files flat:     "file.pdf", "images/..." -> "..."
          3. Normalised names:        MinerU may normalise filenames (e.g. "（"->"_"),
                                     so we replace the normalised prefix with the original
                                     file stem so that paths in JSON match the actual files.
        """
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            names = [n for n in zip_ref.namelist() if n and n != "."]

            # Discover the actual root by finding the deepest common path prefix
            if root_dir is None:
                if names:
                    first = names[0]
                    slash_pos = first.find("/")
                    if slash_pos > 0:
                        root_dir = first[:slash_pos + 1]
                    else:
                        root_dir = ""
                else:
                    root_dir = ""

            # MinerU normalises Chinese/special chars in ZIP entries, e.g.
            #   ZIP entry: "仿真报告-_昆明_...V1/..."
            #   Original:  "仿真报告-（昆明）...V1/"
            # Detect the normalised prefix and replace it with the original.
            original_stem = root_dir.rstrip("/")
            zip_prefix = original_stem
            if names:
                first = names[0]
                slash_pos = first.find("/")
                if slash_pos > 0:
                    zip_prefix = first[:slash_pos]

            # Build rename map: normalised stem -> original stem
            renames = {}
            if zip_prefix and zip_prefix != original_stem:
                self.logger.info(
                    f"[MinerU] ZIP uses normalised prefix '{zip_prefix}', "
                    f"replacing with original '{original_stem}'"
                )

            root_len = len(root_dir)
            extracted_files = []
            for member in zip_ref.infolist():
                filename = member.filename
                if filename == "." or not filename.strip():
                    continue

                if root_dir and filename.startswith(root_dir):
                    path = filename[root_len:]
                else:
                    slash = filename.find("/")
                    path = filename[slash + 1:] if slash > 0 and root_dir else filename

                if not path:
                    continue

                # Replace normalised ZIP prefix with original stem in path
                if zip_prefix and path.startswith(zip_prefix):
                    path = original_stem + path[len(zip_prefix):]

                full_path = os.path.join(extract_to, path)
                if member.is_dir():
                    os.makedirs(full_path, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(full_path), exist_ok=True)
                    with open(full_path, "wb") as f:
                        f.write(zip_ref.read(filename))
                    extracted_files.append(path)

    def _is_http_endpoint_valid(self, url, timeout=5):
        try:
            response = requests.head(url, timeout=timeout, allow_redirects=True)
            return response.status_code in [200, 301, 302, 307, 308]
        except Exception:
            return False

    def check_installation(self, backend: str = "pipeline", server_url: Optional[str] = None) -> tuple[bool, str]:
        reason = ""

        valid_backends = ["pipeline", "vlm-http-client", "vlm-transformers", "vlm-vllm-engine"]
        if backend not in valid_backends:
            reason = "[MinerU] Invalid backend '{backend}'. Valid backends are: {valid_backends}"
            logging.warning(reason)
            return False, reason

        subprocess_kwargs = {
            "capture_output": True,
            "text": True,
            "check": True,
            "encoding": "utf-8",
            "errors": "ignore",
        }

        if platform.system() == "Windows":
            subprocess_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        if server_url is None:
            server_url = self.mineru_server_url

        if backend == "vlm-http-client" and server_url:
            try:
                server_accessible = self._is_http_endpoint_valid(server_url + "/openapi.json")
                logging.info(f"[MinerU] vlm-http-client server check: {server_accessible}")
                if server_accessible:
                    self.using_api = True  # vlm-http-client uses the API server, not CLI
                    return True, reason
                else:
                    reason = f"[MinerU] vlm-http-client server not accessible: {server_url}"
                    logging.warning(f"[MinerU] vlm-http-client server not accessible: {server_url}")
                    return False, reason
            except Exception as e:
                logging.warning(f"[MinerU] vlm-http-client server check failed: {e}")
                try:
                    response = requests.get(server_url, timeout=5)
                    logging.info(f"[MinerU] vlm-http-client server connection check: success with status {response.status_code}")
                    self.using_api = True  # vlm-http-client uses the API server
                    return True, reason
                except Exception as e:
                    reason = f"[MinerU] vlm-http-client server connection check failed: {server_url}: {e}"
                    logging.warning(f"[MinerU] vlm-http-client server connection check failed: {server_url}: {e}")
                    return False, reason

        try:
            result = subprocess.run([str(self.mineru_path), "--version"], **subprocess_kwargs)
            version_info = result.stdout.strip()
            if version_info:
                logging.info(f"[MinerU] Detected version: {version_info}")
            else:
                logging.info("[MinerU] Detected MinerU, but version info is empty.")
            return True, reason
        except subprocess.CalledProcessError as e:
            logging.warning(f"[MinerU] Execution failed (exit code {e.returncode}).")
        except FileNotFoundError:
            logging.warning("[MinerU] MinerU not found. Please install it via: pip install -U 'mineru[core]'")
        except Exception as e:
            logging.error(f"[MinerU] Unexpected error during installation check: {e}")

        # If executable check fails, try API check
        try:
            if self.mineru_api:
                # check openapi.json
                openapi_exists = self._is_http_endpoint_valid(self.mineru_api + "/openapi.json")
                if not openapi_exists:
                    reason = "[MinerU] Failed to detect vaild MinerU API server"
                    return openapi_exists, reason
                logging.info(f"[MinerU] Detected {self.mineru_api}/openapi.json: {openapi_exists}")
                self.using_api = openapi_exists
                return openapi_exists, reason
            else:
                logging.info("[MinerU] api not exists.")
        except Exception as e:
            reason = f"[MinerU] Unexpected error during api check: {e}"
            logging.error(f"[MinerU] Unexpected error during api check: {e}")
        return False, reason

    def _run_mineru(
        self, input_path: Path, output_dir: Path, method: str = "auto", backend: str = "pipeline", lang: Optional[str] = None, server_url: Optional[str] = None, callback: Optional[Callable] = None
    ):
        if self.using_api:
            self._run_mineru_api(input_path, output_dir, method, backend, lang, callback)
        else:
            self._run_mineru_executable(input_path, output_dir, method, backend, lang, server_url, callback)

    def _run_mineru_api(self, input_path: Path, output_dir: Path, method: str = "auto", backend: str = "pipeline", lang: Optional[str] = None, callback: Optional[Callable] = None):
        OUTPUT_ZIP_PATH = os.path.join(str(output_dir), "output.zip")

        pdf_file_path = str(input_path)

        if not os.path.exists(pdf_file_path):
            raise RuntimeError(f"[MinerU] PDF file not exists: {pdf_file_path}")

        pdf_file_name = Path(pdf_file_path).stem.strip()
        # Extract into {output_dir}/{stem}/ so that auto-detect in
        # _extract_zip_no_root can strip the ZIP root correctly:
        #   ZIP entry:  "DFMEA-922-D-变速器/DFMEA-922-D-变速器_content_list.json"
        #   After strip: "DFMEA-922-D-变速器_content_list.json"  (in {stem}/)
        output_path = os.path.join(str(output_dir), pdf_file_name)
        os.makedirs(output_path, exist_ok=True)

        files = {"files": (pdf_file_name + ".pdf", open(pdf_file_path, "rb"), "application/pdf")}

        data = {
            "output_dir": "./output",
            "lang_list": lang,
            "backend": backend,
            "parse_method": method,
            "formula_enable": True,
            "table_enable": True,
            "server_url": None,
            "return_md": True,
            "return_middle_json": True,
            "return_model_output": True,
            "return_content_list": True,
            "return_images": True,
            "response_format_zip": True,
            "start_page_id": 0,
            "end_page_id": 99999,
        }

        headers = {"Accept": "application/json"}
        try:
            self.logger.info(f"[MinerU] invoke api: {self.mineru_api}/file_parse")
            if callback:
                callback(0.20, f"[MinerU] invoke api: {self.mineru_api}/file_parse")
            response = requests.post(url=f"{self.mineru_api}/file_parse", files=files, data=data, headers=headers, timeout=1800)

            response.raise_for_status()
            if response.headers.get("Content-Type") == "application/zip":
                self.logger.info(f"[MinerU] zip file returned, saving to {OUTPUT_ZIP_PATH}...")

                if callback:
                    callback(0.30, f"[MinerU] zip file returned, saving to {OUTPUT_ZIP_PATH}...")

                with open(OUTPUT_ZIP_PATH, "wb") as f:
                    f.write(response.content)

                self.logger.info(f"[MinerU] Unzip to {output_path}...")
                self._extract_zip_no_root(OUTPUT_ZIP_PATH, output_path)

                if callback:
                    callback(0.40, f"[MinerU] Unzip to {output_path}...")
            else:
                self.logger.warning("[MinerU] not zip returned from api：%s " % response.headers.get("Content-Type"))
        except Exception as e:
            raise RuntimeError(f"[MinerU] api failed with exception {e}")
        self.logger.info("[MinerU] Api completed successfully.")

    def _run_mineru_executable(
        self, input_path: Path, output_dir: Path, method: str = "auto", backend: str = "pipeline", lang: Optional[str] = None, server_url: Optional[str] = None, callback: Optional[Callable] = None
    ):
        cmd = [str(self.mineru_path), "-p", str(input_path), "-o", str(output_dir), "-m", method]
        if backend:
            cmd.extend(["-b", backend])
        if lang:
            cmd.extend(["-l", lang])
        if server_url and backend == "vlm-http-client":
            cmd.extend(["-u", server_url])

        self.logger.info(f"[MinerU] Running command: {' '.join(cmd)}")

        subprocess_kwargs = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
            "errors": "ignore",
            "bufsize": 1,
        }

        if platform.system() == "Windows":
            subprocess_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        process = subprocess.Popen(cmd, **subprocess_kwargs)
        stdout_queue, stderr_queue = Queue(), Queue()

        def enqueue_output(pipe, queue, prefix):
            for line in iter(pipe.readline, ""):
                if line.strip():
                    queue.put((prefix, line.strip()))
            pipe.close()

        threading.Thread(target=enqueue_output, args=(process.stdout, stdout_queue, "STDOUT"), daemon=True).start()
        threading.Thread(target=enqueue_output, args=(process.stderr, stderr_queue, "STDERR"), daemon=True).start()

        while process.poll() is None:
            for q in (stdout_queue, stderr_queue):
                try:
                    while True:
                        prefix, line = q.get_nowait()
                        if prefix == "STDOUT":
                            self.logger.info(f"[MinerU] {line}")
                        else:
                            self.logger.warning(f"[MinerU] {line}")
                except Empty:
                    pass
            time.sleep(0.1)

        return_code = process.wait()
        if return_code != 0:
            raise RuntimeError(f"[MinerU] Process failed with exit code {return_code}")
        self.logger.info("[MinerU] Command completed successfully.")

    def __images__(self, fnm, zoomin: int = 1, page_from=0, page_to=600, callback=None):
        self.page_from = page_from
        self.page_to = page_to
        try:
            # pdfplumber/pypdfium2 are not thread-safe; share global lock with RAGFlowPdfParser.
            with sys.modules[LOCK_KEY_pdfplumber]:
                with pdfplumber.open(fnm) if isinstance(fnm, (str, PathLike)) else pdfplumber.open(BytesIO(fnm)) as pdf:
                    self.pdf = pdf
                    self.page_images = [
                        p.to_image(resolution=72 * zoomin, antialias=True).original
                        for _, p in enumerate(self.pdf.pages[page_from:page_to])
                    ]
        except Exception as e:
            self.page_images = None
            self.total_page = 0
            logging.exception(e)

    def _line_tag(self, bx):
        pn = [bx.get("page_idx", bx.get("page_number", 0)) + 1]
        positions = bx.get("bbox", bx.get("box", (0, 0, 0, 0)))
        x0, top, x1, bott = positions

        if hasattr(self, "page_images") and self.page_images:
            pg_idx = bx.get("page_idx", bx.get("page_number", 0))
            if len(self.page_images) > pg_idx:
                page_width, page_height = self.page_images[pg_idx].size
                x0 = (x0 / 1000.0) * page_width
                x1 = (x1 / 1000.0) * page_width
                top = (top / 1000.0) * page_height
                bott = (bott / 1000.0) * page_height

        return "@@{}\t{:.1f}\t{:.1f}\t{:.1f}\t{:.1f}##".format("-".join([str(p) for p in pn]), x0, x1, top, bott)

    def crop(self, text, ZM=1, need_position=False):
        imgs = []
        poss = self.extract_positions(text)
        if not poss:
            if need_position:
                return None, None
            return

        if not getattr(self, "page_images", None):
            self.logger.warning("[MinerU] crop called without page images; skipping image generation.")
            if need_position:
                return None, None
            return

        page_count = len(self.page_images)

        filtered_poss = []
        for pns, left, right, top, bottom in poss:
            if not pns:
                self.logger.warning("[MinerU] Empty page index list in crop; skipping this position.")
                continue
            valid_pns = [p for p in pns if 0 <= p < page_count]
            if not valid_pns:
                self.logger.warning(f"[MinerU] All page indices {pns} out of range for {page_count} pages; skipping.")
                continue
            filtered_poss.append((valid_pns, left, right, top, bottom))

        poss = filtered_poss
        if not poss:
            self.logger.warning("[MinerU] No valid positions after filtering; skip cropping.")
            if need_position:
                return None, None
            return

        max_width = max(np.max([right - left for (_, left, right, _, _) in poss]), 6)
        GAP = 6
        pos = poss[0]
        first_page_idx = pos[0][0]
        poss.insert(0, ([first_page_idx], pos[1], pos[2], max(0, pos[3] - 120), max(pos[3] - GAP, 0)))
        pos = poss[-1]
        last_page_idx = pos[0][-1]
        if not (0 <= last_page_idx < page_count):
            self.logger.warning(f"[MinerU] Last page index {last_page_idx} out of range for {page_count} pages; skipping crop.")
            if need_position:
                return None, None
            return
        last_page_height = self.page_images[last_page_idx].size[1]
        poss.append(
            (
                [last_page_idx],
                pos[1],
                pos[2],
                min(last_page_height, pos[4] + GAP),
                min(last_page_height, pos[4] + 120),
            )
        )

        positions = []
        for ii, (pns, left, right, top, bottom) in enumerate(poss):
            right = left + max_width

            if bottom <= top:
                bottom = top + 2

            for pn in pns[1:]:
                if 0 <= pn - 1 < page_count:
                    bottom += self.page_images[pn - 1].size[1]
                else:
                    self.logger.warning(f"[MinerU] Page index {pn}-1 out of range for {page_count} pages during crop; skipping height accumulation.")

            if not (0 <= pns[0] < page_count):
                self.logger.warning(f"[MinerU] Base page index {pns[0]} out of range for {page_count} pages during crop; skipping this segment.")
                continue

            img0 = self.page_images[pns[0]]
            x0, y0, x1, y1 = int(left), int(top), int(right), int(min(bottom, img0.size[1]))
            crop0 = img0.crop((x0, y0, x1, y1))
            imgs.append(crop0)
            if 0 < ii < len(poss) - 1:
                positions.append((pns[0] + self.page_from, x0, x1, y0, y1))

            bottom -= img0.size[1]
            for pn in pns[1:]:
                if not (0 <= pn < page_count):
                    self.logger.warning(f"[MinerU] Page index {pn} out of range for {page_count} pages during crop; skipping this page.")
                    continue
                page = self.page_images[pn]
                x0, y0, x1, y1 = int(left), 0, int(right), int(min(bottom, page.size[1]))
                cimgp = page.crop((x0, y0, x1, y1))
                imgs.append(cimgp)
                if 0 < ii < len(poss) - 1:
                    positions.append((pn + self.page_from, x0, x1, y0, y1))
                bottom -= page.size[1]

        if not imgs:
            if need_position:
                return None, None
            return

        height = 0
        for img in imgs:
            height += img.size[1] + GAP
        height = int(height)
        width = int(np.max([i.size[0] for i in imgs]))
        pic = Image.new("RGB", (width, height), (245, 245, 245))
        height = 0
        for ii, img in enumerate(imgs):
            if ii == 0 or ii + 1 == len(imgs):
                img = img.convert("RGBA")
                overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                overlay.putalpha(128)
                img = Image.alpha_composite(img, overlay).convert("RGB")
            pic.paste(img, (0, int(height)))
            height += img.size[1] + GAP

        if need_position:
            return pic, positions
        return pic

    @staticmethod
    def _sort_blocks_reading_order(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sort MinerU content_list blocks by page then top-to-bottom reading order (like dstool semantic order)."""

        def _key(item: dict[str, Any]) -> tuple:
            page = item.get("page_idx")
            if page is None:
                page = item.get("page_number", 0)
            try:
                page = int(page)
            except (TypeError, ValueError):
                page = 0
            top = 0.0
            left = 0.0
            bbox = item.get("bbox")
            if bbox is None:
                bbox = item.get("box")
            if isinstance(bbox, (list, tuple)):
                if len(bbox) >= 4 and all(isinstance(x, (int, float)) for x in bbox[:4]):
                    left, top = float(bbox[0]), float(bbox[1])
                elif len(bbox) > 0 and isinstance(bbox[0], (list, tuple)):
                    xs, ys = [], []
                    for pt in bbox:
                        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                            xs.append(float(pt[0]))
                            ys.append(float(pt[1]))
                    if xs and ys:
                        left, top = min(xs), min(ys)
            idx = item.get("block_idx")
            if idx is None:
                idx = item.get("index", 0)
            try:
                idx = int(idx)
            except (TypeError, ValueError):
                idx = 0
            return (page, top, left, idx)

        try:
            return sorted(blocks, key=_key)
        except Exception:
            return blocks


    def _read_output(self, output_dir: Path, file_stem: str, method: str = "auto", backend: str = "pipeline") -> list[dict[str, Any]]:
        # Normalise the file_stem the same way MinerU does (Chinese/special chars -> underscores).
        def _norm(s):
            return re.sub(r"[\s\u4e00-\u9fff（）《》【】\uff08\uff09<>\"':,，。、！~×&·\#]+", "_", s).strip("_")

        norm_stem = _norm(file_stem)

        # Candidate search order (most specific first):
        #   1. {stem}/{stem}_content_list.json          <- exact stem match
        #   2. {stem}/{norm_stem}_content_list.json     <- normalised stem (MinerU normalises filenames)
        #   3. {stem}/auto/{stem}_content_list.json     <- older MinerU vlm backend
        #   4. {stem}/{method}/{stem}_content_list.json <- explicit method subdir
        candidates = [
            output_dir / file_stem / f"{file_stem}_content_list.json",
            output_dir / file_stem / f"{norm_stem}_content_list.json",
            output_dir / file_stem / "auto" / f"{file_stem}_content_list.json",
            output_dir / file_stem / method / f"{file_stem}_content_list.json",
        ]

        json_file = None
        for candidate in candidates:
            if candidate.exists():
                json_file = candidate
                break

        if json_file is None:
            # Fallback: scan the stem directory for any *_content_list.json
            stem_dir = output_dir / file_stem
            if stem_dir.exists():
                matches = list(stem_dir.glob("*_content_list.json"))
                if matches:
                    json_file = matches[0]
                    self.logger.info(f"[MinerU] Found content_list via glob scan: {json_file}")
                else:
                    # Also check subdirs (auto, method, images)
                    for sub in stem_dir.iterdir():
                        if sub.is_dir():
                            matches = list(sub.glob("*_content_list.json"))
                            if matches:
                                json_file = matches[0]
                                self.logger.info(f"[MinerU] Found content_list via subdir glob: {json_file}")
                                break

        if json_file is None:
            available = []
            if stem_dir.exists():
                for root, dirs, files in os.walk(stem_dir):
                    for f in files:
                        available.append(os.path.relpath(os.path.join(root, f), stem_dir))
            self.logger.error(f"[MinerU] Missing content_list.json under {stem_dir}. Available: {available}")
            zip_path = output_dir / "output.zip"
            if zip_path.exists():
                try:
                    with zipfile.ZipFile(zip_path, "r") as zf:
                        self.logger.error(f"[MinerU] ZIP contents: {zf.namelist()[:30]}")
                except Exception as ze:
                    self.logger.error(f"[MinerU] Could not read ZIP: {ze}")
            raise FileNotFoundError(f"[MinerU] Missing content_list.json in {stem_dir}")

        with open(json_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        data = self._sort_blocks_reading_order(data)

        img_base = json_file.parent
        for item in data:
            for key in ("img_path", "table_img_path", "equation_img_path"):
                if key in item and item[key]:
                    item[key] = str((img_base / item[key]).resolve())
        return data

    def _read_markdown_output(self, output_dir: Path, file_stem: str, method: str = "auto") -> str:
        def _norm(s):
            return re.sub(r"[\s\u4e00-\u9fff（）《》【】\uff08\uff09<>\"':,，。、！~×&·\#]+", "_", s).strip("_")

        norm_stem = _norm(file_stem)
        stem_dir = output_dir / file_stem
        candidates = [
            stem_dir / f"{file_stem}.md",
            stem_dir / f"{norm_stem}.md",
            stem_dir / "auto" / f"{file_stem}.md",
            stem_dir / "auto" / f"{norm_stem}.md",
            stem_dir / method / f"{file_stem}.md",
            stem_dir / method / f"{norm_stem}.md",
        ]

        markdown_file = None
        for candidate in candidates:
            if candidate.exists():
                markdown_file = candidate
                break

        if markdown_file is None and stem_dir.exists():
            matches = [
                p for p in stem_dir.rglob("*.md")
                if "images" not in p.parts and p.is_file()
            ]
            if matches:
                matches.sort(key=lambda p: (0 if p.stem in {file_stem, norm_stem} else 1, len(p.parts), len(str(p))))
                markdown_file = matches[0]

        if markdown_file is None:
            return ""

        try:
            return markdown_file.read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:
            self.logger.warning(f"[MinerU] Failed to read markdown output {markdown_file}: {exc}")
            return ""

    @staticmethod
    def _sanitize_markdown_content(markdown_text: str) -> str:
        text = (markdown_text or "").replace("\r\n", "\n").replace("\r", "\n")
        text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", lambda m: (m.group(1) or "").strip(), text)
        text = re.sub(r"<img\b[^>]*alt=['\"]?([^'\">]*)['\"]?[^>]*>", lambda m: (m.group(1) or "").strip(), text, flags=re.IGNORECASE)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _markdown_to_sections(self, markdown_text: str) -> list[tuple[str, str]]:
        sections: list[tuple[str, str]] = []
        if not markdown_text:
            return sections

        current: list[str] = []
        for line in markdown_text.split("\n"):
            stripped = line.rstrip()
            if stripped.strip():
                current.append(stripped)
                continue
            if current:
                sections.append(("\n".join(current), ""))
                current = []
        if current:
            sections.append(("\n".join(current), ""))
        return sections

    def _transfer_to_sections(self, outputs: list[dict[str, Any]], parse_method: str = None):
        sections = []
        for output in outputs:
            section = ""
            match output["type"]:
                case MinerUContentType.TEXT:
                    section = output["text"]
                case MinerUContentType.TABLE:
                    section = output.get("table_body", "") + "\n".join(output.get("table_caption", [])) + "\n".join(output.get("table_footnote", []))
                    if not section.strip():
                        section = "FAILED TO PARSE TABLE"
                case MinerUContentType.IMAGE:
                    section = "".join(output.get("image_caption", [])) + "\n" + "".join(output.get("image_footnote", []))
                case MinerUContentType.EQUATION:
                    raw = (output.get("text") or "").strip()
                    if raw and not (
                        raw.startswith("$$")
                        or raw.startswith(r"\(")
                        or raw.startswith(r"\[")
                    ):
                        section = "$$\n" + raw + "\n$$"
                    else:
                        section = output.get("text") or ""
                case MinerUContentType.CODE:
                    section = output["code_body"] + "\n".join(output.get("code_caption", []))
                case MinerUContentType.LIST:
                    section = "\n".join(output.get("list_items", []))
                case MinerUContentType.DISCARDED:
                    pass

            tag = self._line_tag(output)
            # Embed position tag in the text for "raw" (naive chunk) path: naive_merge only concatenates
            # the first tuple field and drops the second, so tags must live in the string or chunks lose
            # page_num_int/top_int and ES lists them by create_timestamp desc (references appear first).
            if section and parse_method == "manual":
                sections.append((section, output["type"], tag))
            elif section and parse_method == "paper":
                sections.append((section + tag, output["type"]))
            else:
                sections.append((section + tag, output["type"]))
        return sections

    def _transfer_to_tables(self, outputs: list[dict[str, Any]]) -> list:
        """Convert MinerU TABLE blocks to table-entry format for tokenize_table.

        Returns list of ((img_or_none, html_content), positions) tuples.
        """
        tbls = []
        for output in outputs:
            if output.get("type") != MinerUContentType.TABLE.value:
                continue

            # Get table body (HTML format from MinerU)
            table_body = output.get("table_body", "")
            if not table_body:
                continue

            # Get caption and footnote as supplementary text
            caption = "\n".join(output.get("table_caption", []))
            footnote = "\n".join(output.get("table_footnote", []))
            supplemental = ""
            if caption:
                supplemental += caption + "\n"
            if footnote:
                supplemental += footnote + "\n"

            # Combine table body with supplemental text
            html_content = table_body
            if supplemental:
                html_content = table_body + "\n" + supplemental

            # Get position information from bbox - return as list of tuples for add_positions()
            # Format: [(page_num, left, right, top, bottom), ...]
            positions = []
            bbox = output.get("bbox", output.get("position", {}).get("bbox"))
            if bbox:
                # bbox format: [x0, y0, x1, y1] in mm (0-1000)
                # add_positions() expects a zero-based page index and converts
                # it to the one-based value stored in page_num_int.
                pn = output.get("page_idx", output.get("page_number", 0))
                x0, y0, x1, y1 = [float(x) for x in bbox[:4]]
                positions.append((pn, x0, x1, y0, y1))

            tbls.append(((None, html_content), positions))

        return tbls

    def _load_image_blocks(self, outputs: list[dict[str, Any]]) -> list:
        """Load image data from MinerU IMAGE blocks as (PIL_Image, caption) tuples.

        Converts MinerU image blocks to the same table-entry format used by tokenize_table:
            [((PIL_Image, caption_text), positions), ...]

        where positions follow pdfplumber conventions: (page_idx_0based, left, right, top, bottom).
        MinerU coordinates are in mm (0-1000 per page dimension); pdfplumber uses points.
        """
        from PIL import Image as PILImage
        tbls = []
        for output in outputs:
            if output.get("type") != "image":
                continue
            img_path = output.get("img_path")
            if not img_path:
                continue
            path = Path(img_path)
            if not path.exists():
                self.logger.warning(f"[MinerU] Image file not found: {img_path}")
                continue
            try:
                pil_img = PILImage.open(path)
                if pil_img.mode in ("RGBA", "P"):
                    pil_img = pil_img.convert("RGB")
            except Exception as e:
                self.logger.warning(f"[MinerU] Failed to load image {img_path}: {e}")
                continue

            caption = "".join(output.get("image_caption", [])) + "\n" + "".join(output.get("image_footnote", []))
            pn = output.get("page_idx", output.get("page_number", 0))
            bbox = output.get("bbox") or output.get("box")
            if bbox and len(bbox) >= 4:
                # Convert MinerU mm coords to pdfplumber points using page_images dimensions.
                # MinerU bbox: [left_mm, top_mm, right_mm, bottom_mm] where each is 0-1000.
                # pdfplumber coords are in points (1/72 inch). A 612×792pt page = 8.5"×11".
                if hasattr(self, "page_images") and self.page_images:
                    pg_idx = int(pn)
                    if 0 <= pg_idx < len(self.page_images):
                        pw, ph = self.page_images[pg_idx].size
                        left = float(bbox[0]) / 1000.0 * pw
                        top = float(bbox[1]) / 1000.0 * ph
                        right = float(bbox[2]) / 1000.0 * pw
                        bottom = float(bbox[3]) / 1000.0 * ph
                    else:
                        left, top, right, bottom = 0.0, 0.0, 0.0, 0.0
                else:
                    # Fallback: keep as-is (will be treated as absolute pixel coords)
                    left, top, right, bottom = [float(x) for x in bbox[:4]]
            else:
                left, top, right, bottom = 0.0, 0.0, float(pil_img.width), float(pil_img.height)

            positions = [(int(pn), int(left), int(right), int(top), int(bottom))]
            tbls.append(((pil_img, caption), positions))

        return tbls

    def parse_pdf(
        self,
        filepath: str | PathLike[str],
        binary: BytesIO | bytes,
        callback: Optional[Callable] = None,
        *,
        output_dir: Optional[str] = None,
        backend: str = "pipeline",
        lang: Optional[str] = None,
        method: str = "auto",
        server_url: Optional[str] = None,
        delete_output: bool = True,
        parse_method: str = "raw"
    ) -> tuple:
        import shutil

        temp_pdf = None
        created_tmp_dir = False

        # remove spaces, or mineru crash, and _read_output fail too
        file_path = Path(filepath)
        pdf_file_name = file_path.stem.replace(" ", "") + ".pdf"
        pdf_file_path_valid = os.path.join(file_path.parent, pdf_file_name)

        if binary:
            temp_dir = Path(tempfile.mkdtemp(prefix="mineru_bin_pdf_"))
            temp_pdf = temp_dir / pdf_file_name
            with open(temp_pdf, "wb") as f:
                f.write(binary)
            pdf = temp_pdf
            self.logger.info(f"[MinerU] Received binary PDF -> {temp_pdf}")
            if callback:
                callback(0.15, f"[MinerU] Received binary PDF -> {temp_pdf}")
        else:
            if pdf_file_path_valid != filepath:
                self.logger.info(f"[MinerU] Remove all space in file name: {pdf_file_path_valid}")
                shutil.move(filepath, pdf_file_path_valid)
            pdf = Path(pdf_file_path_valid)
            if not pdf.exists():
                if callback:
                    callback(-1, f"[MinerU] PDF not found: {pdf}")
                raise FileNotFoundError(f"[MinerU] PDF not found: {pdf}")

        if output_dir:
            # Never use a single shared folder: concurrent jobs overwrite output.zip and corrupt parses.
            base = Path(output_dir)
            base.mkdir(parents=True, exist_ok=True)
            out_dir = Path(tempfile.mkdtemp(prefix="mineru_job_", dir=str(base)))
            created_tmp_dir = True
        else:
            out_dir = Path(tempfile.mkdtemp(prefix="mineru_pdf_"))
            created_tmp_dir = True

        self.logger.info(f"[MinerU] Output directory: {out_dir}")
        if callback:
            callback(0.15, f"[MinerU] Output directory: {out_dir}")

        self.__images__(pdf, zoomin=1)

        try:
            self._run_mineru(pdf, out_dir, method=method, backend=backend, lang=lang, server_url=server_url, callback=callback)
            try:
                outputs = self._read_output(out_dir, pdf.stem, method=method, backend=backend)
            except Exception:
                if parse_method != "raw":
                    raise
                markdown_text = self._sanitize_markdown_content(
                    self._read_markdown_output(out_dir, pdf.stem, method=method)
                )
                if markdown_text:
                    sections_out = self._markdown_to_sections(markdown_text)
                    self.logger.info(f"[MinerU] Loaded markdown fallback with {len(sections_out)} sections.")
                    if callback:
                        callback(0.75, f"[MinerU] Loaded markdown fallback with {len(sections_out)} sections.")
                    return sections_out, [], []
                raise

            self.logger.info(f"[MinerU] Parsed {len(outputs)} blocks from PDF.")
            if callback:
                callback(0.75, f"[MinerU] Parsed {len(outputs)} blocks from PDF.")

            if parse_method == "raw":
                sections_out = self._transfer_to_sections(outputs, parse_method)
                if sections_out:
                    self.logger.info(f"[MinerU] Converted content_list to {len(sections_out)} ordered sections.")
                    if callback:
                        callback(0.75, f"[MinerU] Converted content_list to {len(sections_out)} ordered sections.")
                    return sections_out, [], []

            # Load images before deleting the temp directory (images are deleted by finally block below).
            mineru_image_tbls = self._load_image_blocks(outputs)
            sections_out = self._transfer_to_sections(outputs, parse_method)
            tables_out = self._transfer_to_tables(outputs)

            return sections_out, tables_out, mineru_image_tbls
        finally:
            if temp_pdf and temp_pdf.exists():
                try:
                    temp_pdf.unlink()
                    temp_pdf.parent.rmdir()
                except Exception:
                    pass
            if delete_output and created_tmp_dir and out_dir.exists():
                try:
                    shutil.rmtree(out_dir)
                except Exception:
                    pass


if __name__ == "__main__":
    parser = MinerUParser("mineru")
    ok, reason = parser.check_installation(
        backend=os.environ.get("MINERU_BACKEND", "pipeline"),
        server_url=os.environ.get("MINERU_SERVER_URL", ""))
    print("MinerU available:", ok)

    filepath = ""
    with open(filepath, "rb") as file:
        outputs = parser.parse_pdf(filepath=filepath, binary=file.read())
        for output in outputs:
            print(output)
