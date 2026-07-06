#!/usr/bin/env python3
"""Run complex workflow smoke tests through the running RAGFlow API."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import threading
import time
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.utils.crypt import crypt  # noqa: E402


@dataclass
class ComplexResult:
    workflow_id: str
    title: str
    components: str
    create_ok: bool
    get_ok: bool
    run_ok: bool
    canvas_id: str = ""
    status_code: int | None = None
    elapsed_ms: float = 0.0
    events: str = ""
    message: str = ""


class MockAPIHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        if self.path.startswith("/api/status"):
            self._send_json(
                {
                    "ok": True,
                    "service": "workflow-complex-smoke",
                    "status": "healthy",
                    "latency_ms": 12,
                    "path": self.path,
                }
            )
            return
        self.send_error(404)

    def _send_json(self, payload: dict[str, Any]) -> None:
        blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)


def start_mock_server(host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), MockAPIHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def base_dsl(components: dict[str, Any]) -> dict[str, Any]:
    return {
        "components": components,
        "path": [],
        "history": [],
        "retrieval": [],
        "messages": [],
        "globals": {
            "sys.query": "",
            "sys.user_id": "",
            "sys.files": [],
            "sys.conversation_turns": 0,
        },
    }


def begin(params: dict[str, Any], downstream: list[str]) -> dict[str, Any]:
    return {
        "upstream": [],
        "downstream": downstream,
        "obj": {
            "component_name": "Begin",
            "params": {
                "mode": "task",
                "prologue": "",
                "enablePrologue": False,
                "inputs": params,
            },
        },
    }


def message(content: str, upstream: list[str], downstream: list[str] | None = None) -> dict[str, Any]:
    return {
        "upstream": upstream,
        "downstream": downstream or [],
        "obj": {
            "component_name": "Message",
            "params": {"content": [content]},
        },
    }


def llm_params(llm_id: str, sys_prompt: str, user_prompt: str, max_tokens: int = 512) -> dict[str, Any]:
    return {
        "temperature": 0.1,
        "temperatureEnabled": True,
        "top_p": 0.3,
        "topPEnabled": False,
        "frequency_penalty": 0.7,
        "frequencyPenaltyEnabled": False,
        "presence_penalty": 0.4,
        "presencePenaltyEnabled": False,
        "max_tokens": max_tokens,
        "maxTokensEnabled": False,
        "llm_id": llm_id,
        "max_retries": 1,
        "delay_after_error": 1,
        "sys_prompt": sys_prompt,
        "user_prompt": "",
        "prompts": [{"role": "user", "content": user_prompt}],
        "message_history_window_size": 1,
        "max_rounds": 1,
        "description": "",
        "visual_files_var": "",
        "tools": [],
        "mcp": [],
        "exception_method": "",
        "exception_goto": [],
        "exception_default_value": "",
        "outputs": {"content": {"type": "string", "value": ""}},
    }


def query_rewriter(llm_id: str, query: str, upstream: list[str], downstream: list[str]) -> dict[str, Any]:
    return {
        "upstream": upstream,
        "downstream": downstream,
        "obj": {
            "component_name": "QueryRewriter",
            "params": {
                "query": query,
                "llm_id": llm_id,
                "max_length": 180,
                "max_tokens": 256,
                "maxTokensEnabled": False,
                "max_retries": 1,
                "delay_after_error": 1,
                "temperature": 0.1,
                "temperatureEnabled": True,
                "top_p": 0.3,
                "topPEnabled": False,
                "frequency_penalty": 0.7,
                "frequencyPenaltyEnabled": False,
                "presence_penalty": 0.4,
                "presencePenaltyEnabled": False,
                "outputs": {"rewritten_query": {"type": "string", "value": ""}},
            },
        },
    }


def keyword_extractor(llm_id: str, query: str, upstream: list[str], downstream: list[str]) -> dict[str, Any]:
    return {
        "upstream": upstream,
        "downstream": downstream,
        "obj": {
            "component_name": "KeywordExtractor",
            "params": {
                "query": query,
                "llm_id": llm_id,
                "max_tokens": 256,
                "maxTokensEnabled": False,
                "max_retries": 1,
                "delay_after_error": 1,
                "temperature": 0.1,
                "temperatureEnabled": True,
                "top_p": 0.3,
                "topPEnabled": False,
                "frequency_penalty": 0.7,
                "frequencyPenaltyEnabled": False,
                "presence_penalty": 0.4,
                "presencePenaltyEnabled": False,
                "outputs": {"keywords": {"type": "string", "value": ""}},
            },
        },
    }


def retrieval(rerank_id: str, query: str, upstream: list[str], downstream: list[str]) -> dict[str, Any]:
    return {
        "upstream": upstream,
        "downstream": downstream,
        "obj": {
            "component_name": "Retrieval",
            "params": {
                "query": query,
                "top_n": 8,
                "top_k": 30,
                "kb_ids": [],
                "rerank_id": rerank_id,
                "empty_response": "没有检索到匹配片段。",
                "similarity_threshold": 0.3,
                "keywords_similarity_weight": 0.5,
                "keyword": True,
                "query_optimization": True,
                "multi_query": False,
                "chunk_expansion": False,
                "use_kg": False,
                "cross_languages": [],
                "outputs": {
                    "formalized_content": {"type": "string", "value": ""},
                    "json": {"type": "Array<Object>", "value": []},
                },
            },
        },
    }


def qa_decision_workflow(llm_id: str, rerank_id: str) -> dict[str, Any]:
    return base_dsl(
        {
            "begin": begin(
                {
                    "question": {
                        "name": "用户问题",
                        "type": "paragraph",
                        "value": "登录后页面提示网络错误 502，应该怎么排查并归类？",
                        "optional": False,
                        "options": [],
                    },
                    "score": {
                        "name": "风险评分",
                        "type": "integer",
                        "value": "86",
                        "optional": False,
                        "options": [],
                    },
                },
                ["QueryRewriter:Normalize"],
            ),
            "QueryRewriter:Normalize": query_rewriter(
                llm_id,
                "begin@question",
                ["begin"],
                ["KeywordExtractor:Extract", "Retrieval:Policy"],
            ),
            "KeywordExtractor:Extract": keyword_extractor(
                llm_id,
                "QueryRewriter:Normalize@rewritten_query",
                ["QueryRewriter:Normalize"],
                ["LLM:Answer"],
            ),
            "Retrieval:Policy": retrieval(
                rerank_id,
                "QueryRewriter:Normalize@rewritten_query",
                ["QueryRewriter:Normalize"],
                ["LLM:Answer"],
            ),
            "LLM:Answer": {
                "upstream": ["KeywordExtractor:Extract", "Retrieval:Policy"],
                "downstream": ["Categorize:Ticket"],
                "obj": {
                    "component_name": "LLM",
                    "params": llm_params(
                        llm_id,
                        "你是企业运维问答助手，必须结合关键词和检索内容给出简洁排查建议。",
                        "原始问题：{begin@question}\n优化问题：{QueryRewriter:Normalize@rewritten_query}\n关键词：{KeywordExtractor:Extract@keywords}\n检索内容：{Retrieval:Policy@formalized_content}\n请输出 3 条排查建议。",
                    ),
                },
            },
            "Categorize:Ticket": {
                "upstream": ["LLM:Answer"],
                "downstream": [],
                "obj": {
                    "component_name": "Categorize",
                    "params": {
                        "query": "begin@question",
                        "llm_id": llm_id,
                        "parameter": "Precise",
                        "message_history_window_size": 1,
                        "max_tokens": 256,
                        "maxTokensEnabled": False,
                        "max_retries": 1,
                        "delay_after_error": 1,
                        "temperature": 0.1,
                        "temperatureEnabled": True,
                        "top_p": 0.3,
                        "topPEnabled": False,
                        "frequency_penalty": 0.7,
                        "frequencyPenaltyEnabled": False,
                        "presence_penalty": 0.4,
                        "presencePenaltyEnabled": False,
                        "items": [
                            {
                                "uuid": "technical_case",
                                "name": "技术问题",
                                "description": "登录失败、502、504、接口异常、服务不可用等系统问题。",
                                "examples": [{"value": "登录后提示 502"}, {"value": "接口超时"}],
                            },
                            {
                                "uuid": "business_case",
                                "name": "业务咨询",
                                "description": "流程、政策、价格、套餐等业务咨询。",
                                "examples": [{"value": "采购流程怎么走"}],
                            },
                        ],
                        "category_description": {
                            "技术问题": {
                                "description": "登录失败、502、504、接口异常、服务不可用等系统问题。",
                                "examples": ["登录后提示 502", "接口超时"],
                                "to": ["Switch:Risk"],
                            },
                            "业务咨询": {
                                "description": "流程、政策、价格、套餐等业务咨询。",
                                "examples": ["采购流程怎么走"],
                                "to": ["Switch:Risk"],
                            },
                        },
                        "outputs": {"category_name": {"type": "string"}},
                    },
                },
            },
            "Switch:Risk": {
                "upstream": ["Categorize:Ticket"],
                "downstream": [],
                "obj": {
                    "component_name": "Switch",
                    "params": {
                        "conditions": [
                            {
                                "logical_operator": "and",
                                "items": [{"cpn_id": "begin@score", "operator": "≥", "value": "80"}],
                                "to": ["Message:HighRisk"],
                            }
                        ],
                        "end_cpn_ids": ["Message:Normal"],
                    },
                },
            },
            "Message:HighRisk": message(
                "分类：{Categorize:Ticket@category_name}\n风险评分：{begin@score}\n关键词：{KeywordExtractor:Extract@keywords}\n回答：{LLM:Answer@content}",
                ["Switch:Risk"],
            ),
            "Message:Normal": message(
                "分类：{Categorize:Ticket@category_name}\n风险评分：{begin@score}\n回答：{LLM:Answer@content}",
                ["Switch:Risk"],
            ),
        }
    )


def plugin_processing_workflow(llm_id: str, mock_base: str) -> dict[str, Any]:
    return base_dsl(
        {
            "begin": begin(
                {
                    "keyword": {
                        "name": "接口关键词",
                        "type": "line",
                        "value": "server-health",
                        "optional": False,
                        "options": [],
                    },
                    "math_question": {
                        "name": "计算问题",
                        "type": "paragraph",
                        "value": "某产品成本 128 元，售价 199 元，销售 350 件，毛利是多少？",
                        "optional": False,
                        "options": [],
                    },
                    "chart_request": {
                        "name": "图表需求",
                        "type": "paragraph",
                        "value": "请生成柱状图：一月 120，二月 180，三月 150，四月 210，标题为季度访问量。",
                        "optional": False,
                        "options": [],
                    },
                    "items": {
                        "name": "循环条目",
                        "type": "json",
                        "value": ["接口检查", "毛利计算", "图表生成"],
                        "optional": False,
                        "options": [],
                    },
                },
                ["Invoke:SystemAPI", "Calculator:Math", "ChartGenerator:Chart", "Iteration:Items"],
            ),
            "Invoke:SystemAPI": {
                "upstream": ["begin"],
                "downstream": ["LLM:Summary"],
                "obj": {
                    "component_name": "Invoke",
                    "params": {
                        "url": f"{mock_base}/api/status?keyword={{begin@keyword}}",
                        "method": "GET",
                        "headers": '{\n  "Accept": "application/json"\n}',
                        "variables": [],
                        "proxy": "",
                        "clean_html": False,
                        "timeout": 10,
                        "outputs": {
                            "status_code": {"type": "number", "value": 0},
                            "ok": {"type": "boolean", "value": False},
                            "result": {"type": "string", "value": ""},
                            "json": {"type": "json", "value": {}},
                            "headers": {"type": "json", "value": {}},
                            "response": {"type": "json", "value": {}},
                        },
                    },
                },
            },
            "Calculator:Math": {
                "upstream": ["begin"],
                "downstream": ["LLM:Summary"],
                "obj": {
                    "component_name": "Calculator",
                    "params": {
                        "query": "begin@math_question",
                        "llm_id": llm_id,
                        "max_tokens": 512,
                        "maxTokensEnabled": False,
                        "max_retries": 1,
                        "delay_after_error": 1,
                        "temperature": 0.1,
                        "temperatureEnabled": True,
                        "top_p": 0.3,
                        "topPEnabled": False,
                        "frequency_penalty": 0.7,
                        "frequencyPenaltyEnabled": False,
                        "presence_penalty": 0.4,
                        "presencePenaltyEnabled": False,
                        "outputs": {
                            "detailed_process": {"type": "string", "value": ""},
                            "final_answer": {"type": "string", "value": ""},
                        },
                    },
                },
            },
            "ChartGenerator:Chart": {
                "upstream": ["begin"],
                "downstream": ["LLM:Summary"],
                "obj": {
                    "component_name": "ChartGenerator",
                    "params": {
                        "query": "begin@chart_request",
                        "llm_id": llm_id,
                        "max_tokens": 512,
                        "maxTokensEnabled": False,
                        "max_retries": 1,
                        "delay_after_error": 1,
                        "temperature": 0.1,
                        "temperatureEnabled": True,
                        "top_p": 0.3,
                        "topPEnabled": False,
                        "frequency_penalty": 0.7,
                        "frequencyPenaltyEnabled": False,
                        "presence_penalty": 0.4,
                        "presencePenaltyEnabled": False,
                        "outputs": {
                            "download_url": {"type": "string", "value": ""},
                            "file_url": {"type": "string", "value": ""},
                            "image_url": {"type": "string", "value": ""},
                        },
                    },
                },
            },
            "Iteration:Items": {
                "upstream": ["begin"],
                "downstream": ["LLM:Summary"],
                "obj": {
                    "component_name": "Iteration",
                    "params": {
                        "items_ref": "begin@items",
                        "outputs": {
                            "summary_list": {
                                "ref": "LLM:LoopSummary@content",
                                "type": "Array<string>",
                            }
                        },
                    },
                },
            },
            "IterationItem:Item": {
                "parent_id": "Iteration:Items",
                "upstream": ["Iteration:Items"],
                "downstream": ["LLM:LoopSummary"],
                "obj": {
                    "component_name": "IterationItem",
                    "params": {"outputs": {"index": {"type": "integer"}, "item": {"type": "unknown"}}},
                },
            },
            "LLM:LoopSummary": {
                "parent_id": "Iteration:Items",
                "upstream": ["IterationItem:Item"],
                "downstream": [],
                "obj": {
                    "component_name": "LLM",
                    "params": llm_params(
                        llm_id,
                        "你是循环处理助手。",
                        "当前条目：{IterationItem:Item@item}\n请输出一句中文处理说明。",
                        256,
                    ),
                },
            },
            "LLM:Summary": {
                "upstream": ["Invoke:SystemAPI", "Calculator:Math", "ChartGenerator:Chart", "Iteration:Items"],
                "downstream": ["Message:Result"],
                "obj": {
                    "component_name": "LLM",
                    "params": llm_params(
                        llm_id,
                        "你是工作流结果汇总助手。",
                        "接口状态：{Invoke:SystemAPI@status_code}\n接口结果：{Invoke:SystemAPI@result}\n计算答案：{Calculator:Math@final_answer}\n图表地址：{ChartGenerator:Chart@download_url}\n循环结果：{Iteration:Items@summary_list}\n请输出一段中文汇总。",
                    ),
                },
            },
            "Message:Result": message(
                "复杂插件流结果：\n{LLM:Summary@content}\n图表下载：{ChartGenerator:Chart@download_url}",
                ["LLM:Summary"],
            ),
        }
    )


def read_completion(response: httpx.Response, output: Path) -> tuple[bool, str, str]:
    output.write_text(response.text, encoding="utf-8")
    if response.status_code >= 400:
        return False, "", response.text[:500]
    events = []
    messages = []
    for line in response.text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload:
            continue
        try:
            body = json.loads(payload)
        except Exception:
            messages.append(payload[:200])
            continue
        if body.get("code") not in (None, 0):
            return False, ",".join(events), str(body.get("message") or body)[:500]
        event = body.get("event") or ""
        if event:
            events.append(event)
        data = body.get("data")
        if isinstance(data, dict) and data.get("error"):
            return False, ",".join(events), str(data.get("error"))[:500]
        if event == "message" and isinstance(data, dict):
            messages.append(str(data.get("content") or ""))
    return bool(events) and "workflow_finished" in events, ",".join(events), "".join(messages)[-800:]


def write_report(args: argparse.Namespace, rows: list[ComplexResult], output: Path) -> None:
    run_ok = sum(1 for row in rows if row.run_ok)
    lines = [
        "# 复杂工作流组件插件测试报告",
        "",
        f"- 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 测试账号: `{args.email}`",
        f"- API 地址: `{args.base_url}`",
        f"- 测试工作流: {len(rows)}",
        f"- 创建成功: {sum(1 for row in rows if row.create_ok)}/{len(rows)}",
        f"- 读取成功: {sum(1 for row in rows if row.get_ok)}/{len(rows)}",
        f"- 执行成功: {run_ok}/{len(rows)}",
        "",
        "## 覆盖范围",
        "",
        "- 基础组件: 知识检索、生成回答、对话窗口、问题分类、问题优化、关键词提取、条件判断、循环。",
        "- 插件组件: 系统 API 访问、数值计算器、图表绘制。",
        "- 本轮按要求未执行图片去水印和 OCR，它们需要前端接入真实 IP、端口和文件后再做专项测试。",
        "",
        "## 明细",
        "",
        "| 工作流 | 组件 | 创建 | 读取 | 执行 | HTTP | 耗时 | 说明 |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row.title}<br>`{row.workflow_id}` | `{row.components}` | "
            f"{'通过' if row.create_ok else '失败'} | {'通过' if row.get_ok else '失败'} | "
            f"{'通过' if row.run_ok else '失败'} | {row.status_code or ''} | {row.elapsed_ms:.1f} ms | {row.message[:300]} |"
        )
    output.write_text("\n".join(lines), encoding="utf-8")


def write_csv(rows: list[ComplexResult], output: Path) -> None:
    with output.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(asdict(rows[0]).keys()))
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
    parser.add_argument("--mock-port", type=int, default=18081)
    parser.add_argument("--default-llm-id", default="qwen-plus@Tongyi-Qianwen")
    parser.add_argument("--default-rerank-id", default="qwen3-rerank@Tongyi-Qianwen")
    parser.add_argument("--timeout", type=float, default=240)
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    mock = start_mock_server(args.mock_bind_host, args.mock_port)
    mock_base = f"http://{args.mock_public_host}:{args.mock_port}"
    workflows = [
        (
            "complex_qa_decision_flow",
            "复杂基础组件流：优化检索分类决策问答",
            qa_decision_workflow(args.default_llm_id, args.default_rerank_id),
        ),
        (
            "complex_plugin_processing_flow",
            "复杂插件处理流：系统接口计算图表循环汇总",
            plugin_processing_workflow(args.default_llm_id, mock_base),
        ),
    ]

    rows: list[ComplexResult] = []
    try:
        with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=args.timeout, trust_env=False) as client:
            login = client.post("/v1/user/login", json={"email": args.email, "password": crypt(args.password)})
            try:
                body = login.json()
            except Exception as exc:
                raise SystemExit(f"login failed: HTTP {login.status_code}, {login.text[:300]!r}") from exc
            if login.status_code >= 400 or body.get("code") != 0:
                raise SystemExit(f"login failed: HTTP {login.status_code}, code={body.get('code')}, message={body.get('message')}")
            auth = login.headers.get("Authorization") or (body.get("data") or {}).get("access_token")
            headers = {"Authorization": auth}

            for workflow_id, title, dsl in workflows:
                started = time.perf_counter()
                components = []
                for cpn in dsl["components"].values():
                    name = cpn["obj"]["component_name"]
                    if name not in components:
                        components.append(name)
                row = ComplexResult(
                    workflow_id=workflow_id,
                    title=title,
                    components=",".join(components),
                    create_ok=False,
                    get_ok=False,
                    run_ok=False,
                )
                (output_dir / f"{workflow_id}.dsl.json").write_text(
                    json.dumps(dsl, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                try:
                    create_resp = client.post(
                        "/v1/canvas/set",
                        headers=headers,
                        json={
                            "title": f"complex-smoke-{workflow_id}-{int(time.time() * 1000)}",
                            "dsl": dsl,
                            "avatar": "",
                            "canvas_category": "agent_canvas",
                        },
                    )
                    create_body = create_resp.json()
                    row.status_code = create_resp.status_code
                    if create_resp.status_code >= 400 or create_body.get("code") != 0:
                        row.message = f"创建失败: HTTP {create_resp.status_code}, code={create_body.get('code')}, {create_body.get('message')}"
                        continue
                    row.create_ok = True
                    row.canvas_id = (create_body.get("data") or {}).get("id", "")

                    get_resp = client.get(f"/v1/canvas/get/{row.canvas_id}", headers=headers)
                    get_body = get_resp.json()
                    row.get_ok = get_resp.status_code < 400 and get_body.get("code") == 0
                    if not row.get_ok:
                        row.message = f"读取失败: HTTP {get_resp.status_code}, code={get_body.get('code')}, {get_body.get('message')}"
                        continue

                    completion_resp = client.post(
                        "/v1/canvas/completion",
                        headers=headers,
                        json={
                            "id": row.canvas_id,
                            "query": "复杂工作流 smoke test",
                            "files": [],
                            "inputs": (dsl["components"]["begin"]["obj"]["params"]["inputs"]),
                        },
                    )
                    row.status_code = completion_resp.status_code
                    ok, events, detail = read_completion(completion_resp, output_dir / f"{workflow_id}.sse.log")
                    row.run_ok = ok
                    row.events = events
                    row.message = detail or events[-300:]
                except Exception as exc:
                    row.message = f"{exc.__class__.__name__}: {exc}"
                finally:
                    row.elapsed_ms = (time.perf_counter() - started) * 1000
                    rows.append(row)

        write_csv(rows, output_dir / "workflow-complex-smoke-results.csv")
        write_report(args, rows, output_dir / "workflow-complex-smoke-report.md")
        print(f"wrote {output_dir / 'workflow-complex-smoke-report.md'}")
        return 0 if all(row.create_ok and row.get_ok and row.run_ok for row in rows) else 1
    finally:
        mock.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
