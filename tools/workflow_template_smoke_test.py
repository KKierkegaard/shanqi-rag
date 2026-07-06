#!/usr/bin/env python3
"""Smoke-test workflow templates through the running RAGFlow API."""

from __future__ import annotations

import argparse
import base64
import copy
import csv
import io
import json
import sys
import threading
import time
import zipfile
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.utils.crypt import crypt  # noqa: E402


PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)


@dataclass
class TemplateResult:
    template_id: str
    title: str
    components: str
    create_ok: bool
    get_ok: bool
    run_mode: str
    run_ok: bool | None
    canvas_id: str = ""
    status_code: int | None = None
    app_code: int | None = None
    elapsed_ms: float = 0.0
    message: str = ""


class MockPluginHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        if self.path.startswith("/api/status"):
            self._send_json({"ok": True, "status": "mock-ok", "path": self.path})
            return
        if self.path.startswith("/mock-image.png"):
            self._send_bytes(PNG_1X1, "image/png")
            return
        self.send_error(404)

    def do_POST(self) -> None:
        if self.path.startswith("/api/remove-watermark"):
            self._send_bytes(PNG_1X1, "image/png")
            return
        if self.path.startswith("/file_parse"):
            mem = io.BytesIO()
            with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("input/input.md", "# OCR Mock\n\n这是 OCR 插件 mock 返回的 Markdown 内容。")
            self._send_bytes(mem.getvalue(), "application/zip")
            return
        self.send_error(404)

    def _send_json(self, payload: dict[str, Any]) -> None:
        blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(blob, "application/json")

    def _send_bytes(self, blob: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)


def start_mock_server(host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), MockPluginHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def normalize_dsl(raw: Any) -> dict[str, Any]:
    dsl = copy.deepcopy(raw)
    if not isinstance(dsl, dict):
        raise RuntimeError("template dsl is not an object")
    dsl.setdefault("path", [])
    dsl.setdefault("history", [])
    dsl.setdefault("retrieval", [])
    dsl.setdefault("messages", [])
    dsl.setdefault(
        "globals",
        {
            "sys.query": "",
            "sys.user_id": "",
            "sys.files": [],
            "sys.conversation_turns": 0,
        },
    )
    return dsl


def component_names(dsl: dict[str, Any]) -> list[str]:
    names = []
    for cpn in (dsl.get("components") or {}).values():
        name = (((cpn or {}).get("obj") or {}).get("component_name") or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def patch_template_for_test(template_id: str, dsl: dict[str, Any], mock_base: str, default_llm_id: str = "", default_rerank_id: str = "") -> dict[str, Any]:
    def adapt_model_ids(value: Any) -> Any:
        if isinstance(value, dict):
            updated = {}
            for key, item in value.items():
                if key == "llm_id" and default_llm_id:
                    updated[key] = default_llm_id
                elif key == "rerank_id":
                    updated[key] = default_rerank_id or ""
                else:
                    updated[key] = adapt_model_ids(item)
            return updated
        if isinstance(value, list):
            return [adapt_model_ids(item) for item in value]
        return value

    dsl = adapt_model_ids(dsl)
    components = dsl.get("components") or {}
    for component_id, cpn in components.items():
        params = ((cpn or {}).get("obj") or {}).get("params") or {}
        name = ((cpn or {}).get("obj") or {}).get("component_name")
        if name == "Invoke":
            params["url"] = f"{mock_base}/api/status?keyword={{begin@keyword}}"
            params["timeout"] = 10
        elif name == "WatermarkRemover":
            params["api_host"] = mock_base
            params["api_port"] = ""
            params["api_url"] = f"{mock_base}/api/remove-watermark"
            params["timeout"] = 10
        elif name == "MinerUOCR":
            params["mineru_host"] = mock_base
            params["mineru_port"] = ""
            params["mineru_url"] = mock_base
        elif name in {"LLM", "Categorize", "QueryRewriter", "KeywordExtractor", "Calculator", "ChartGenerator"}:
            params["max_tokens"] = min(int(params.get("max_tokens") or 256), 256)
            params["max_retries"] = min(int(params.get("max_retries") or 1), 1)
    return dsl


def run_inputs(template_id: str) -> dict[str, Any]:
    png_data_url = "data:image/png;base64," + base64.b64encode(PNG_1X1).decode("ascii")
    return {
        "result_text": "工作流输出窗口 smoke test 通过。",
        "question": "登录后页面提示网络错误 502 应该归类为什么问题？",
        "raw_question": "我登录时候老是网络错误，咋排查？",
        "source_text": "RAGFlow 工作流支持知识检索、问答生成、OCR、图表绘制和系统 API 访问。",
        "score": 86,
        "files": ["合同.pdf", "发票.png"],
        "requirement": "分别输出一句话摘要。",
        "keyword": "health",
        "math_question": "某产品成本 128 元，售价 199 元，销售 350 件，毛利是多少？",
        "chart_request": "请生成柱状图：一月 120，二月 180，三月 150，四月 210，标题为季度访问量。",
        "image_file": {"name": "input.png", "content": png_data_url, "mime_type": "image/png"},
        "ocr_file": {"name": "input.png", "content": png_data_url, "mime_type": "image/png"},
        "summary_requirement": "提取三条要点。",
        "topic": "并发测试报告",
        "requirements": "输出三条中文要点。",
    }


def build_begin_inputs(dsl: dict[str, Any]) -> dict[str, Any]:
    values = run_inputs("")
    begin_params = (((dsl.get("components") or {}).get("begin") or {}).get("obj") or {}).get("params") or {}
    form_inputs = copy.deepcopy(begin_params.get("inputs") or {})
    for key, spec in form_inputs.items():
        if isinstance(spec, dict):
            spec["value"] = values.get(key, spec.get("value"))
    return form_inputs


def should_run(template_id: str, components: list[str]) -> tuple[str, bool]:
    external = {"WatermarkRemover", "MinerUOCR", "Invoke"}
    if set(components) & external:
        return "mock_run", True
    return "direct_run", True


def should_skip(
    template_id: str,
    components: list[str],
    skip_template_ids: set[str],
    skip_components: set[str],
) -> tuple[bool, str]:
    if template_id in skip_template_ids:
        return True, f"按参数跳过模板 {template_id}"
    matched = sorted(set(components) & skip_components)
    if matched:
        return True, f"按参数跳过组件 {','.join(matched)}"
    return False, ""


def read_completion(response: httpx.Response) -> tuple[bool, str]:
    text = response.text
    if response.status_code >= 400:
        return False, text[:500]
    if not text.strip():
        return False, "empty completion response"

    event_count = 0
    messages = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload:
            continue
        event_count += 1
        try:
            body = json.loads(payload)
        except Exception:
            messages.append(payload[:200])
            continue
        if body.get("code") not in (None, 0):
            return False, str(body.get("message") or body)[:500]
        event = body.get("event")
        data = body.get("data")
        if event:
            messages.append(str(event))
        if isinstance(data, dict) and data.get("error"):
            return False, str(data.get("error"))[:500]
    if event_count == 0:
        return False, text[:500]
    return True, ",".join(messages[-8:])


def render_report(args: argparse.Namespace, rows: list[TemplateResult], output: Path) -> None:
    total = len(rows)
    create_ok = sum(1 for r in rows if r.create_ok)
    get_ok = sum(1 for r in rows if r.get_ok)
    runnable = [r for r in rows if r.run_ok is not None]
    run_ok = sum(1 for r in runnable if r.run_ok)
    lines = [
        "# 工作流模板与组件插件可用性测试报告",
        "",
        f"- 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 测试账号: `{args.email}`",
        f"- API 地址: `{args.base_url}`",
        f"- 模板总数: {total}",
        f"- 创建成功: {create_ok}/{total}",
        f"- 读取成功: {get_ok}/{total}",
        f"- 执行成功: {run_ok}/{len(runnable)}",
        "",
        "## 明细",
        "",
        "| 模板 | 组件 | 创建 | 读取 | 执行模式 | 执行 | 耗时 | 说明 |",
        "|---|---|---:|---:|---|---:|---:|---|",
    ]
    for r in rows:
        run_text = "未执行" if r.run_ok is None else ("通过" if r.run_ok else "失败")
        lines.append(
            f"| {r.title}<br>`{r.template_id}` | `{r.components}` | "
            f"{'通过' if r.create_ok else '失败'} | {'通过' if r.get_ok else '失败'} | "
            f"{r.run_mode} | {run_text} | {r.elapsed_ms:.1f} ms | {r.message[:260]} |"
        )
    lines.extend(
        [
            "",
            "## 结论",
            "",
            "- 本测试会逐个从模板创建工作流并读取保存结果，覆盖前端“从模板创建”的核心链路。",
            "- 对 `图片去水印`、`OCR`、`系统 API 访问` 使用临时 mock 服务替换示例 IP/端口后执行，验证插件调用和输出变量链路。",
            "- 对 LLM 类组件按当前账号可用模型实跑；如果模型配置不可用，会在明细中显示具体错误。",
            "",
        ]
    )
    output.write_text("\n".join(lines), encoding="utf-8")


def write_csv(rows: list[TemplateResult], output: Path) -> None:
    with output.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(asdict(rows[0]).keys()) if rows else [])
        if rows:
            writer.writeheader()
            for row in rows:
                writer.writerow(asdict(row))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1")
    parser.add_argument("--email", default="1@1.com")
    parser.add_argument("--password", default="123456")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--mock-bind-host", default="0.0.0.0")
    parser.add_argument("--mock-public-host", default="172.18.0.1")
    parser.add_argument("--mock-port", type=int, default=18080)
    parser.add_argument("--default-llm-id", default="")
    parser.add_argument("--default-rerank-id", default="")
    parser.add_argument("--skip-template-id", action="append", default=[])
    parser.add_argument("--skip-component", action="append", default=[])
    parser.add_argument("--timeout", type=float, default=240)
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    mock = start_mock_server(args.mock_bind_host, args.mock_port)
    mock_base = f"http://{args.mock_public_host}:{args.mock_port}"
    rows: list[TemplateResult] = []
    try:
        with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=args.timeout, trust_env=False) as client:
            login = client.post("/v1/user/login", json={"email": args.email, "password": crypt(args.password)})
            try:
                body = login.json()
            except Exception as exc:
                raise SystemExit(
                    f"login failed: HTTP {login.status_code}, non-json response={login.text[:300]!r}"
                ) from exc
            if login.status_code >= 400 or body.get("code") != 0:
                raise SystemExit(f"login failed: HTTP {login.status_code}, code={body.get('code')}, message={body.get('message')}")
            auth = login.headers.get("Authorization") or (body.get("data") or {}).get("access_token")
            headers = {"Authorization": auth}

            templates_resp = client.get("/v1/canvas/templates", headers=headers)
            templates_body = templates_resp.json()
            if templates_resp.status_code >= 400 or templates_body.get("code") != 0:
                raise SystemExit(f"list templates failed: {templates_body}")
            templates = templates_body.get("data") or []
            (output_dir / "templates.json").write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")
            skip_template_ids = set(args.skip_template_id or [])
            skip_components = set(args.skip_component or [])

            for template in templates:
                started = time.perf_counter()
                template_id = template.get("id", "")
                title = (template.get("title") or {}).get("zh") or template_id
                dsl = patch_template_for_test(
                    template_id,
                    normalize_dsl(template.get("dsl")),
                    mock_base,
                    args.default_llm_id,
                    args.default_rerank_id,
                )
                components = component_names(dsl)
                skip_it, skip_reason = should_skip(template_id, components, skip_template_ids, skip_components)
                run_mode, run_it = should_run(template_id, components)
                row = TemplateResult(
                    template_id=template_id,
                    title=title,
                    components=",".join(components),
                    create_ok=False,
                    get_ok=False,
                    run_mode=run_mode,
                    run_ok=None if not run_it else False,
                )
                if skip_it:
                    row.run_mode = "skipped"
                    row.run_ok = None
                    row.message = skip_reason
                    row.elapsed_ms = (time.perf_counter() - started) * 1000
                    rows.append(row)
                    continue
                try:
                    create_resp = client.post(
                        "/v1/canvas/set",
                        headers=headers,
                        json={
                            "title": f"smoke-{template_id}-{int(time.time() * 1000)}",
                            "dsl": dsl,
                            "avatar": template.get("avatar", ""),
                            "canvas_category": template.get("canvas_category", "agent_canvas"),
                        },
                    )
                    create_body = create_resp.json()
                    row.status_code = create_resp.status_code
                    row.app_code = create_body.get("code")
                    if create_resp.status_code >= 400 or create_body.get("code") != 0:
                        row.message = f"创建失败: HTTP {create_resp.status_code}, code={create_body.get('code')}, {create_body.get('message')}"
                        rows.append(row)
                        continue
                    row.create_ok = True
                    row.canvas_id = (create_body.get("data") or {}).get("id", "")

                    get_resp = client.get(f"/v1/canvas/get/{row.canvas_id}", headers=headers)
                    get_body = get_resp.json()
                    row.get_ok = get_resp.status_code < 400 and get_body.get("code") == 0
                    if not row.get_ok:
                        row.message = f"读取失败: HTTP {get_resp.status_code}, code={get_body.get('code')}, {get_body.get('message')}"
                        rows.append(row)
                        continue

                    if run_it:
                        completion_resp = client.post(
                            "/v1/canvas/completion",
                            headers=headers,
                            json={
                                "id": row.canvas_id,
                                "query": "工作流 smoke test",
                                "files": [],
                                "inputs": build_begin_inputs(dsl),
                            },
                        )
                        ok, detail = read_completion(completion_resp)
                        row.status_code = completion_resp.status_code
                        row.run_ok = ok
                        row.message = detail
                    else:
                        row.message = "只做创建和读取校验。"
                except Exception as exc:
                    row.message = f"{exc.__class__.__name__}: {exc}"
                finally:
                    row.elapsed_ms = (time.perf_counter() - started) * 1000
                    rows.append(row)

        write_csv(rows, output_dir / "workflow-template-smoke-results.csv")
        render_report(args, rows, output_dir / "workflow-template-smoke-report.md")
        print(f"wrote {output_dir / 'workflow-template-smoke-report.md'}")
        failed = [r for r in rows if not (r.create_ok and r.get_ok and (r.run_ok is not False))]
        return 1 if failed else 0
    finally:
        mock.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
