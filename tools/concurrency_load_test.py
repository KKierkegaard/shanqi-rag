#!/usr/bin/env python3
"""Concurrent load test helper for local RAGFlow deployments.

Examples:
  python tools/concurrency_load_test.py --email you@example.com --password pass --scenarios login --total 100 --concurrency 20
  python tools/concurrency_load_test.py --email you@example.com --password pass --scenarios qa --total 50 --concurrency 10
  python tools/concurrency_load_test.py --email you@example.com --password pass --scenarios qa,docgen --total 30 --concurrency 6
  python tools/concurrency_load_test.py --email you@example.com --password pass --scenarios agent_workflow --total 50 --concurrency 20
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import statistics
import sys
import time
import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


VALID_SCENARIOS = {"login", "qa", "docgen", "manager_parse", "page_nav", "agent_workflow"}
TERMINAL_DOCGEN_STATUSES = {"completed", "failed"}
DONE_OR_FAIL = {"3", "4"}


@dataclass(frozen=True)
class Account:
    email: str
    password: str
    role: str = "user"


@dataclass
class Sample:
    scenario: str
    ok: bool
    elapsed_ms: float
    status_code: int | None = None
    app_code: int | None = None
    error: str = ""
    task_id: str = ""
    account: str = ""
    detail: str = ""


@dataclass
class ProbeSample:
    target: str
    url: str
    ok: bool
    elapsed_ms: float
    status_code: int | None = None
    error: str = ""
    failure_kind: str = ""
    at_seconds: float = 0.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run concurrent RAGFlow login, QA, doc generation, and agent workflow load tests.")
    parser.add_argument("--base-url", default=os.getenv("RAGFLOW_BASE_URL", "http://127.0.0.1:9380"), help="RAGFlow web/API base URL.")
    parser.add_argument("--email", default=os.getenv("RAGFLOW_EMAIL"), help="Login email. Can also use RAGFLOW_EMAIL.")
    parser.add_argument("--password", default=os.getenv("RAGFLOW_PASSWORD"), help="Login password. Can also use RAGFLOW_PASSWORD.")
    parser.add_argument("--accounts-file", help="Optional JSON/CSV file with email,password accounts.")
    parser.add_argument("--scenarios", default="login", help="Comma-separated scenarios: login,qa,docgen,manager_parse,page_nav,agent_workflow.")
    parser.add_argument("--mix", default="", help="Optional weights, for example login=2,qa=5,docgen=1,manager_parse=1,page_nav=1,agent_workflow=1.")
    parser.add_argument("--total", type=int, default=100, help="Total operations across selected scenarios.")
    parser.add_argument("--concurrency", type=int, default=10, help="Number of concurrent workers.")
    parser.add_argument("--timeout", type=float, default=300.0, help="HTTP request timeout in seconds.")
    parser.add_argument("--progress-interval", type=float, default=5.0, help="Progress print interval in seconds. Use 0 to disable.")
    parser.add_argument("--fail-on-error", action="store_true", help="Exit non-zero if any operation fails.")
    parser.add_argument("--json-output", help="Write detailed samples and summary to this JSON file.")

    parser.add_argument("--dialog-id", help="Existing dialog id for QA. If omitted, the script creates a temporary dialog.")
    parser.add_argument("--qa-question", default="Please give a concise self-check answer for this load test.", help="QA question text.")
    parser.add_argument("--qa-stream", action="store_true", help="Use stream=true for QA completion requests.")
    parser.add_argument("--login-per-operation", action="store_true", help="Login before every QA/docgen operation.")

    parser.add_argument("--doc-type", default="a1", help="Document generation doc_type, for example a1, a2-1, a3.")
    parser.add_argument("--doc-topic", default="Concurrent load test document", help="Document generation topic.")
    parser.add_argument("--docgen-poll", action="store_true", help="Poll doc generation task until completed/failed.")
    parser.add_argument("--docgen-poll-interval", type=float, default=3.0, help="Doc generation poll interval in seconds.")
    parser.add_argument("--docgen-poll-timeout", type=float, default=900.0, help="Doc generation poll timeout in seconds.")
    parser.add_argument("--parse-poll", action="store_true", help="Poll manager file parsing until done/failed.")
    parser.add_argument("--parse-poll-interval", type=float, default=3.0, help="Manager file parse poll interval in seconds.")
    parser.add_argument("--parse-poll-timeout", type=float, default=300.0, help="Manager file parse poll timeout in seconds.")
    parser.add_argument(
        "--nav-routes",
        default="/login,/knowledge,/chat,/file,/doc-gen,/next-chats,/datasets,/files,/user-setting/profile",
        help="Comma-separated frontend routes visited by page_nav.",
    )
    parser.add_argument("--nav-rounds", type=int, default=1, help="How many times each page_nav operation loops over nav routes.")
    parser.add_argument("--nav-skip-apis", action="store_true", help="Only request frontend routes in page_nav; skip page API calls.")
    parser.add_argument("--agent-workflow-run", action="store_true", help="Run the created workflow through /v1/canvas/completion after saving it.")
    parser.add_argument("--agent-workflow-template", default="wf_tpl_basic_message", help="Template id used by agent_workflow. Defaults to the lightweight message workflow.")
    parser.add_argument("--agent-workflow-input", default="智能体工作流并发压测输出。", help="Input text for the lightweight agent workflow.")

    parser.add_argument("--guard-probes", action="store_true", help="Continuously probe login/navigation health while the load test is running.")
    parser.add_argument("--guard-interval", type=float, default=1.0, help="Seconds between guard probe rounds.")
    parser.add_argument("--guard-timeout", type=float, default=5.0, help="Per-probe timeout in seconds.")
    parser.add_argument("--guard-extra-seconds", type=float, default=0.0, help="Continue guard probes for this many seconds after load workers finish.")
    parser.add_argument(
        "--guard-public-paths",
        default="/,/v1/system/ping,/v1/user/login/channels",
        help="Comma-separated paths probed through --base-url. These protect frontend/login availability.",
    )
    parser.add_argument(
        "--guard-main-ports",
        default=os.getenv("RAGFLOW_GUARD_MAIN_PORTS", ""),
        help="Comma-separated direct main API ports, for example 9380,9384. Empty means do not probe direct main ports.",
    )
    parser.add_argument(
        "--guard-heavy-ports",
        default=os.getenv("RAGFLOW_GUARD_HEAVY_PORTS", ""),
        help="Comma-separated direct heavy API ports, for example 9383. Empty means do not probe direct heavy ports.",
    )
    parser.add_argument("--guard-output", help="Write guard probe samples to this JSON file.")
    parser.add_argument("--fail-on-guard-error", action="store_true", help="Exit non-zero if any guard probe sees timeout, connection failure, or HTTP 502/503/504.")
    return parser.parse_args()


def load_accounts(args: argparse.Namespace) -> list[Account]:
    if args.accounts_file:
        path = Path(args.accounts_file)
        if not path.exists():
            raise SystemExit(f"accounts file not found: {path}")
        if path.suffix.lower() == ".json":
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw = raw.get("accounts", [])
            accounts = [Account(str(item["email"]), str(item["password"]), str(item.get("role", "user"))) for item in raw]
        else:
            with path.open("r", encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                accounts = [Account(row["email"], row["password"], row.get("role", "user")) for row in reader]
        if not accounts:
            raise SystemExit("accounts file has no accounts")
        return accounts

    if not args.email or not args.password:
        raise SystemExit("provide --email/--password, RAGFLOW_EMAIL/RAGFLOW_PASSWORD, or --accounts-file")
    return [Account(args.email, args.password)]


def parse_scenarios(raw: str) -> list[str]:
    scenarios = [item.strip() for item in raw.split(",") if item.strip()]
    if not scenarios:
        raise SystemExit("at least one scenario is required")
    invalid = sorted(set(scenarios) - VALID_SCENARIOS)
    if invalid:
        raise SystemExit(f"invalid scenario(s): {', '.join(invalid)}")
    return scenarios


def parse_mix(raw: str, scenarios: list[str]) -> dict[str, int]:
    if not raw:
        return {scenario: 1 for scenario in scenarios}
    weights: dict[str, int] = {}
    for part in raw.split(","):
        if not part.strip():
            continue
        if "=" not in part:
            raise SystemExit("--mix must look like login=2,qa=5,docgen=1")
        name, value = part.split("=", 1)
        name = name.strip()
        if name not in VALID_SCENARIOS:
            raise SystemExit(f"invalid --mix scenario: {name}")
        weights[name] = max(0, int(value))
    for scenario in scenarios:
        weights.setdefault(scenario, 0)
    weights = {name: weight for name, weight in weights.items() if name in scenarios and weight > 0}
    if not weights:
        raise SystemExit("--mix produced no runnable scenarios")
    return weights


def build_plan(total: int, weights: dict[str, int]) -> list[str]:
    names = list(weights)
    weighted = [weights[name] for name in names]
    return random.choices(names, weights=weighted, k=total)


async def read_json_response(response: httpx.Response) -> dict[str, Any]:
    try:
        return response.json()
    except Exception:
        text = response.text[:500]
        return {"code": None, "message": f"non-json response: {text}"}


def format_exception(exc: Exception) -> str:
    message = str(exc)
    return message if message else exc.__class__.__name__


async def login(client: httpx.AsyncClient, account: Account) -> tuple[str, dict[str, Any], int]:
    encrypted_password = encrypt_password(account.password)
    response = await client.post("/v1/user/login", json={"email": account.email, "password": encrypted_password})
    payload = await read_json_response(response)
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}: {payload.get('message') or response.text[:200]}")
    if payload.get("code") != 0:
        raise RuntimeError(f"app code {payload.get('code')}: {payload.get('message')}")

    auth = response.headers.get("Authorization")
    if not auth:
        auth = (payload.get("data") or {}).get("access_token", "")
    if not auth:
        raise RuntimeError("login succeeded but no Authorization/access_token was returned")
    return auth, payload, response.status_code


def encrypt_password(password: str) -> str:
    try:
        from api.utils.crypt import crypt
    except ModuleNotFoundError as exc:
        missing_name = exc.name or ""
        if missing_name.startswith(("Cryptodome", "Crypto")):
            raise RuntimeError(
                "password encryption dependency is missing. Run this script in the RAGFlow Python environment, "
                "for example: uv run python tools/concurrency_load_test.py ..."
            ) from exc
        raise
    return crypt(password)


async def create_dialog(client: httpx.AsyncClient, auth: str) -> str:
    payload = {
        "name": f"load-test-dialog-{uuid.uuid4().hex[:8]}",
        "description": "Temporary dialog for concurrency load testing",
        "kb_ids": [],
        "prompt_config": {
            "system": "You are a concise assistant used for load testing.",
            "prologue": "Hello.",
            "quote": True,
            "keyword": False,
            "query_optimization": False,
            "multi_query": False,
            "chunk_expansion": False,
            "use_kg": False,
            "parameters": [],
        },
        "llm_setting": {"temperature": 0.1, "top_p": 0.3, "max_tokens": 256},
        "top_n": 5,
        "top_k": 20,
        "similarity_threshold": 0.2,
        "vector_similarity_weight": 0.3,
    }
    response = await client.post("/v1/dialog/set", headers={"Authorization": auth}, json=payload)
    body = await read_json_response(response)
    if response.status_code >= 400 or body.get("code") != 0:
        raise RuntimeError(f"create dialog failed: HTTP {response.status_code}, code={body.get('code')}, message={body.get('message')}")
    dialog_id = (body.get("data") or {}).get("id")
    if not dialog_id:
        raise RuntimeError("create dialog response did not contain data.id")
    return dialog_id


async def timed_login_with_auth(client: httpx.AsyncClient, account: Account) -> tuple[Sample, str]:
    start = time.perf_counter()
    try:
        auth, payload, status_code = await login(client, account)
        return Sample("login", True, (time.perf_counter() - start) * 1000, status_code=status_code, app_code=payload.get("code"), account=account.email), auth
    except Exception as exc:
        return Sample("login", False, (time.perf_counter() - start) * 1000, error=format_exception(exc), account=account.email), ""


async def timed_login(client: httpx.AsyncClient, account: Account) -> Sample:
    sample, _ = await timed_login_with_auth(client, account)
    return sample


async def timed_qa(client: httpx.AsyncClient, account: Account, auth: str, args: argparse.Namespace, dialog_id: str) -> Sample:
    start = time.perf_counter()
    try:
        if args.login_per_operation:
            auth, _, _ = await login(client, account)

        conversation_id = uuid.uuid4().hex
        set_payload = {
            "conversation_id": conversation_id,
            "is_new": True,
            "name": f"load-test-conv-{conversation_id[:8]}",
            "dialog_id": dialog_id,
        }
        set_response = await client.post("/v1/conversation/set", headers={"Authorization": auth}, json=set_payload)
        set_body = await read_json_response(set_response)
        if set_response.status_code >= 400 or set_body.get("code") != 0:
            raise RuntimeError(f"set conversation failed: HTTP {set_response.status_code}, code={set_body.get('code')}, message={set_body.get('message')}")

        user_message_id = uuid.uuid4().hex
        completion_payload = {
            "conversation_id": conversation_id,
            "messages": [
                {"role": "assistant", "content": "Hello.", "id": uuid.uuid4().hex},
                {"role": "user", "content": args.qa_question, "id": user_message_id},
            ],
            "stream": bool(args.qa_stream),
        }
        response = await client.post("/v1/conversation/completion", headers={"Authorization": auth}, json=completion_payload)
        body = await read_json_response(response)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {body.get('message')}")
        if not args.qa_stream and body.get("code") != 0:
            raise RuntimeError(f"app code {body.get('code')}: {body.get('message')}")
        return Sample("qa", True, (time.perf_counter() - start) * 1000, status_code=response.status_code, app_code=body.get("code"), account=account.email)
    except Exception as exc:
        return Sample("qa", False, (time.perf_counter() - start) * 1000, error=format_exception(exc), account=account.email)


async def timed_docgen(client: httpx.AsyncClient, account: Account, auth: str, args: argparse.Namespace) -> Sample:
    start = time.perf_counter()
    task_id = ""
    try:
        if args.login_per_operation:
            auth, _, _ = await login(client, account)

        files = {
            "topic": (None, args.doc_topic),
            "doc_type": (None, args.doc_type),
            "reference_examples": (None, "[]"),
        }
        response = await client.post("/v1/doc_gen/generate", headers={"Authorization": auth}, files=files)
        body = await read_json_response(response)
        if response.status_code >= 400 or body.get("code") != 0:
            raise RuntimeError(f"generate failed: HTTP {response.status_code}, code={body.get('code')}, message={body.get('message')}")
        task_id = (body.get("data") or {}).get("task_id", "")

        if args.docgen_poll and task_id:
            deadline = time.monotonic() + args.docgen_poll_timeout
            status = ""
            while time.monotonic() < deadline:
                await asyncio.sleep(args.docgen_poll_interval)
                status_response = await client.get(f"/v1/doc_gen/task/{task_id}", headers={"Authorization": auth})
                status_body = await read_json_response(status_response)
                if status_response.status_code >= 400 or status_body.get("code") != 0:
                    raise RuntimeError(f"task poll failed: HTTP {status_response.status_code}, code={status_body.get('code')}, message={status_body.get('message')}")
                status = (status_body.get("data") or {}).get("status", "")
                if status in TERMINAL_DOCGEN_STATUSES:
                    break
            if status != "completed":
                raise RuntimeError(f"docgen task {task_id} ended with status '{status or 'timeout'}'")

        return Sample("docgen", True, (time.perf_counter() - start) * 1000, status_code=response.status_code, app_code=body.get("code"), task_id=task_id, account=account.email)
    except Exception as exc:
        return Sample("docgen", False, (time.perf_counter() - start) * 1000, error=format_exception(exc), task_id=task_id, account=account.email)


async def timed_manager_parse(client: httpx.AsyncClient, account: Account, auth: str, args: argparse.Namespace) -> Sample:
    start = time.perf_counter()
    try:
        if account.role != "department_manager":
            raise RuntimeError(f"manager_parse requires department_manager account, got role={account.role}")
        if args.login_per_operation:
            auth, _, _ = await login(client, account)

        kb_payload = {
            "name": f"load-test-kb-{uuid.uuid4().hex[:8]}",
            "description": "Concurrent manager file parse load test",
            "parser_id": "naive",
        }
        kb_response = await client.post("/v1/kb/create", headers={"Authorization": auth}, json=kb_payload)
        kb_body = await read_json_response(kb_response)
        if kb_response.status_code >= 400 or kb_body.get("code") != 0:
            raise RuntimeError(f"create kb failed: HTTP {kb_response.status_code}, code={kb_body.get('code')}, message={kb_body.get('message')}")
        kb_id = (kb_body.get("data") or {}).get("kb_id")
        if not kb_id:
            raise RuntimeError("create kb response did not contain data.kb_id")

        content = (
            "RAGFlow concurrent parse test file.\n"
            f"account={account.email}\n"
            f"request_id={uuid.uuid4().hex}\n"
            "This tiny document is uploaded and scheduled for parsing by a department manager.\n"
        ).encode("utf-8")
        files = {
            "kb_id": (None, kb_id),
            "file": (f"load-test-{uuid.uuid4().hex[:8]}.txt", content, "text/plain"),
        }
        upload_response = await client.post("/v1/document/upload", headers={"Authorization": auth}, files=files)
        upload_body = await read_json_response(upload_response)
        if upload_response.status_code >= 400 or upload_body.get("code") != 0:
            raise RuntimeError(f"upload failed: HTTP {upload_response.status_code}, code={upload_body.get('code')}, message={upload_body.get('message')}")
        uploaded = upload_body.get("data") or []
        doc_ids = [item.get("id") for item in uploaded if item.get("id")]
        if not doc_ids:
            raise RuntimeError("upload response did not contain document ids")

        run_response = await client.post("/v1/document/run", headers={"Authorization": auth}, json={"doc_ids": doc_ids, "run": "1"})
        run_body = await read_json_response(run_response)
        if run_response.status_code >= 400 or run_body.get("code") != 0:
            raise RuntimeError(f"parse run failed: HTTP {run_response.status_code}, code={run_body.get('code')}, message={run_body.get('message')}")

        if args.parse_poll:
            deadline = time.monotonic() + args.parse_poll_timeout
            latest_status = ""
            while time.monotonic() < deadline:
                await asyncio.sleep(args.parse_poll_interval)
                list_response = await client.post(
                    "/v1/document/list",
                    headers={"Authorization": auth},
                    json={"kb_id": kb_id, "page": 1, "page_size": 10, "keywords": ""},
                )
                list_body = await read_json_response(list_response)
                if list_response.status_code >= 400 or list_body.get("code") != 0:
                    raise RuntimeError(f"parse poll failed: HTTP {list_response.status_code}, code={list_body.get('code')}, message={list_body.get('message')}")
                docs = (list_body.get("data") or {}).get("docs") or list_body.get("data") or []
                matched = [doc for doc in docs if doc.get("id") in doc_ids]
                statuses = {str(doc.get("run", "")) for doc in matched}
                latest_status = ",".join(sorted(statuses))
                if statuses and statuses <= DONE_OR_FAIL:
                    break
            if latest_status != "3":
                raise RuntimeError(f"parse docs {doc_ids} ended with status '{latest_status or 'timeout'}'")

        return Sample("manager_parse", True, (time.perf_counter() - start) * 1000, status_code=run_response.status_code, app_code=run_body.get("code"), task_id=",".join(doc_ids), account=account.email)
    except Exception as exc:
        return Sample("manager_parse", False, (time.perf_counter() - start) * 1000, error=format_exception(exc), account=account.email)


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def replace_url_port(base_url: str, port: int) -> str:
    parsed = urlparse(base_url)
    scheme = parsed.scheme or "http"
    host = parsed.hostname or "127.0.0.1"
    netloc = f"{host}:{port}"
    return urlunparse((scheme, netloc, "", "", "", ""))


def split_csv(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def classify_probe_failure(status_code: int | None, error: str) -> str:
    if status_code in {502, 503, 504}:
        return f"http_{status_code}"
    if status_code is not None and status_code >= 400:
        return f"http_{status_code}"
    lowered = error.lower()
    if "timeout" in lowered or "timed out" in lowered:
        return "timeout"
    if error:
        return "connection_error"
    return ""


def build_guard_targets(args: argparse.Namespace) -> list[tuple[str, str]]:
    base_url = args.base_url.rstrip("/")
    targets: list[tuple[str, str]] = []
    for path in split_csv(args.guard_public_paths):
        normalized = path if path.startswith("/") else f"/{path}"
        label = "public:" + (normalized if normalized != "/" else "root")
        targets.append((label, f"{base_url}{normalized}"))

    for port in split_csv(args.guard_main_ports):
        direct_base = replace_url_port(base_url, int(port))
        targets.append((f"main:{port}:ping", f"{direct_base}/v1/system/ping"))
        targets.append((f"main:{port}:login_channels", f"{direct_base}/v1/user/login/channels"))

    for port in split_csv(args.guard_heavy_ports):
        direct_base = replace_url_port(base_url, int(port))
        targets.append((f"heavy:{port}:ping", f"{direct_base}/v1/system/ping"))

    seen: set[tuple[str, str]] = set()
    unique_targets: list[tuple[str, str]] = []
    for target in targets:
        if target in seen:
            continue
        seen.add(target)
        unique_targets.append(target)
    return unique_targets


async def probe_once(client: httpx.AsyncClient, target: str, url: str, started: float) -> ProbeSample:
    begin = time.perf_counter()
    try:
        response = await client.get(url, headers={"Accept": "text/html,application/json"})
        elapsed_ms = (time.perf_counter() - begin) * 1000
        ok = response.status_code < 400
        failure_kind = "" if ok else classify_probe_failure(response.status_code, "")
        return ProbeSample(
            target=target,
            url=url,
            ok=ok,
            elapsed_ms=elapsed_ms,
            status_code=response.status_code,
            failure_kind=failure_kind,
            at_seconds=time.perf_counter() - started,
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - begin) * 1000
        error = format_exception(exc)
        return ProbeSample(
            target=target,
            url=url,
            ok=False,
            elapsed_ms=elapsed_ms,
            error=error,
            failure_kind=classify_probe_failure(None, error),
            at_seconds=time.perf_counter() - started,
        )


async def guard_probe_runner(args: argparse.Namespace, stop_event: asyncio.Event, samples: list[ProbeSample], started: float) -> None:
    targets = build_guard_targets(args)
    if not targets:
        return
    timeout = httpx.Timeout(args.guard_timeout)
    limits = httpx.Limits(max_connections=max(10, len(targets) * 2), max_keepalive_connections=max(5, len(targets)))
    async with httpx.AsyncClient(timeout=timeout, limits=limits, follow_redirects=False, trust_env=False) as client:
        while not stop_event.is_set():
            probes = [probe_once(client, target, url, started) for target, url in targets]
            samples.extend(await asyncio.gather(*probes))
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=max(args.guard_interval, 0.1))
            except asyncio.TimeoutError:
                pass


def summarize_guard_samples(samples: list[ProbeSample]) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "count": len(samples),
        "ok": sum(1 for sample in samples if sample.ok),
        "failed": sum(1 for sample in samples if not sample.ok),
        "hard_failures": sum(1 for sample in samples if sample.failure_kind in {"timeout", "connection_error", "http_502", "http_503", "http_504"}),
        "targets": {},
    }
    for target in sorted({sample.target for sample in samples}):
        items = [sample for sample in samples if sample.target == target]
        latencies = [sample.elapsed_ms for sample in items]
        failures = [sample for sample in items if not sample.ok]
        failure_kinds: dict[str, int] = {}
        status_codes: dict[str, int] = {}
        for sample in items:
            if sample.status_code is not None:
                status_codes[str(sample.status_code)] = status_codes.get(str(sample.status_code), 0) + 1
            if sample.failure_kind:
                failure_kinds[sample.failure_kind] = failure_kinds.get(sample.failure_kind, 0) + 1
        summary["targets"][target] = {
            "count": len(items),
            "ok": len(items) - len(failures),
            "failed": len(failures),
            "availability": (len(items) - len(failures)) / len(items) if items else 0,
            "avg_ms": statistics.mean(latencies) if latencies else 0,
            "p95_ms": percentile(latencies, 95),
            "max_ms": max(latencies) if latencies else 0,
            "status_codes": status_codes,
            "failure_kinds": failure_kinds,
            "first_failure": asdict(failures[0]) if failures else None,
        }
    return summary


async def timed_page_nav(client: httpx.AsyncClient, account: Account, auth: str, args: argparse.Namespace) -> Sample:
    start = time.perf_counter()
    steps: list[dict[str, Any]] = []
    last_status: int | None = None
    last_code: int | None = None
    try:
        if args.login_per_operation:
            auth, _, _ = await login(client, account)

        routes = [route.strip() for route in args.nav_routes.split(",") if route.strip()]
        for _ in range(max(1, args.nav_rounds)):
            for route in routes:
                step_start = time.perf_counter()
                response = await client.get(route, headers={"Authorization": auth, "Accept": "text/html"})
                elapsed = (time.perf_counter() - step_start) * 1000
                content_type = response.headers.get("content-type", "")
                ok = response.status_code < 400 and "text/html" in content_type
                last_status = response.status_code
                steps.append(
                    {
                        "kind": "page",
                        "method": "GET",
                        "path": route,
                        "status": response.status_code,
                        "elapsed_ms": round(elapsed, 1),
                        "ok": ok,
                        "content_type": content_type.split(";")[0],
                    }
                )
                if not ok:
                    raise RuntimeError(f"page navigation failed: GET {route} HTTP {response.status_code}, content_type={content_type}")

        if not args.nav_skip_apis:
            api_calls: list[tuple[str, str, dict[str, Any] | None]] = [
                ("GET", "/v1/user/info", None),
                ("GET", "/v1/user/tenant_info", None),
                ("GET", "/v1/system/version", None),
                ("GET", "/v1/dialog/list", None),
                ("GET", "/v1/file/list", None),
                ("GET", "/v1/doc_gen/types", None),
                ("GET", "/v1/doc_gen/tasks", None),
                ("GET", "/v1/llm/list", None),
                ("POST", "/v1/kb/list", {"page": 1, "page_size": 10, "keywords": ""}),
            ]
            for method, path, payload in api_calls:
                step_start = time.perf_counter()
                if method == "GET":
                    response = await client.get(path, headers={"Authorization": auth})
                else:
                    response = await client.post(path, headers={"Authorization": auth}, json=payload)
                body = await read_json_response(response)
                elapsed = (time.perf_counter() - step_start) * 1000
                app_code = body.get("code")
                ok = response.status_code < 400 and app_code == 0
                last_status = response.status_code
                last_code = app_code
                steps.append(
                    {
                        "kind": "api",
                        "method": method,
                        "path": path,
                        "status": response.status_code,
                        "code": app_code,
                        "elapsed_ms": round(elapsed, 1),
                        "ok": ok,
                        "message": str(body.get("message") or "")[:200],
                    }
                )
                if not ok:
                    raise RuntimeError(f"page API failed: {method} {path} HTTP {response.status_code}, code={app_code}, message={body.get('message')}")

        return Sample(
            "page_nav",
            True,
            (time.perf_counter() - start) * 1000,
            status_code=last_status,
            app_code=last_code,
            account=account.email,
            task_id=f"steps={len(steps)}",
            detail=compact_json(steps),
        )
    except Exception as exc:
        return Sample(
            "page_nav",
            False,
            (time.perf_counter() - start) * 1000,
            status_code=last_status,
            app_code=last_code,
            error=format_exception(exc),
            account=account.email,
            task_id=f"steps={len(steps)}",
            detail=compact_json(steps),
        )


async def read_sse_response(response: httpx.Response) -> tuple[bool, str]:
    text = response.text
    if response.status_code >= 400:
        return False, text[:500]
    try:
        body = response.json()
        if isinstance(body, dict) and body.get("code") not in (None, 0):
            return False, str(body.get("message") or body)[:500]
    except Exception:
        pass
    if not text.strip():
        return False, "empty workflow completion response"

    last_payload = ""
    event_count = 0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload:
            continue
        event_count += 1
        last_payload = payload
        try:
            body = json.loads(payload)
        except Exception:
            continue
        if body.get("code") not in (None, 0):
            return False, str(body.get("message") or payload)[:500]
    if event_count == 0:
        return False, text[:500] or "workflow completion response had no SSE data"
    return True, last_payload[:500]


def normalize_workflow_dsl(raw_dsl: Any) -> dict[str, Any]:
    dsl = deepcopy(raw_dsl)
    if not isinstance(dsl, dict):
        raise RuntimeError("workflow template dsl is not an object")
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


async def timed_agent_workflow(client: httpx.AsyncClient, account: Account, auth: str, args: argparse.Namespace) -> Sample:
    start = time.perf_counter()
    steps: list[dict[str, Any]] = []
    last_status: int | None = None
    last_code: int | None = None
    canvas_id = ""
    try:
        if args.login_per_operation:
            auth, _, _ = await login(client, account)

        step_start = time.perf_counter()
        templates_response = await client.get("/v1/canvas/templates", headers={"Authorization": auth})
        templates_body = await read_json_response(templates_response)
        templates_elapsed = (time.perf_counter() - step_start) * 1000
        last_status = templates_response.status_code
        last_code = templates_body.get("code")
        steps.append(
            {
                "kind": "api",
                "method": "GET",
                "path": "/v1/canvas/templates",
                "status": templates_response.status_code,
                "code": templates_body.get("code"),
                "elapsed_ms": round(templates_elapsed, 1),
                "ok": templates_response.status_code < 400 and templates_body.get("code") == 0,
            }
        )
        if templates_response.status_code >= 400 or templates_body.get("code") != 0:
            raise RuntimeError(
                f"list workflow templates failed: HTTP {templates_response.status_code}, "
                f"code={templates_body.get('code')}, message={templates_body.get('message')}"
            )

        templates = templates_body.get("data") or []
        template = next((item for item in templates if item.get("id") == args.agent_workflow_template), None)
        if not template:
            template = next((item for item in templates if item.get("dsl")), None)
        if not template:
            raise RuntimeError("workflow template list did not contain usable dsl")

        dsl = normalize_workflow_dsl(template.get("dsl"))
        title = f"load-test-agent-workflow-{uuid.uuid4().hex[:8]}"
        set_payload = {
            "title": title,
            "dsl": dsl,
            "avatar": template.get("avatar", ""),
            "canvas_category": template.get("canvas_category", "agent_canvas"),
        }
        step_start = time.perf_counter()
        set_response = await client.post("/v1/canvas/set", headers={"Authorization": auth}, json=set_payload)
        set_body = await read_json_response(set_response)
        set_elapsed = (time.perf_counter() - step_start) * 1000
        last_status = set_response.status_code
        last_code = set_body.get("code")
        steps.append(
            {
                "kind": "api",
                "method": "POST",
                "path": "/v1/canvas/set",
                "status": set_response.status_code,
                "code": set_body.get("code"),
                "elapsed_ms": round(set_elapsed, 1),
                "ok": set_response.status_code < 400 and set_body.get("code") == 0,
                "title": title,
            }
        )
        if set_response.status_code >= 400 or set_body.get("code") != 0:
            raise RuntimeError(f"save workflow failed: HTTP {set_response.status_code}, code={set_body.get('code')}, message={set_body.get('message')}")

        saved = set_body.get("data") or {}
        canvas_id = saved.get("id", "")
        if not canvas_id:
            raise RuntimeError("save workflow response did not contain data.id")

        if args.agent_workflow_run:
            run_payload = {
                "id": canvas_id,
                "query": args.agent_workflow_input,
                "inputs": {"result_text": args.agent_workflow_input},
                "files": [],
            }
            step_start = time.perf_counter()
            run_response = await client.post("/v1/canvas/completion", headers={"Authorization": auth}, json=run_payload)
            ok_sse, sse_detail = await read_sse_response(run_response)
            run_elapsed = (time.perf_counter() - step_start) * 1000
            last_status = run_response.status_code
            steps.append(
                {
                    "kind": "sse",
                    "method": "POST",
                    "path": "/v1/canvas/completion",
                    "status": run_response.status_code,
                    "elapsed_ms": round(run_elapsed, 1),
                    "ok": ok_sse,
                    "canvas_id": canvas_id,
                    "message": sse_detail,
                }
            )
            if not ok_sse:
                raise RuntimeError(f"run workflow failed: HTTP {run_response.status_code}, message={sse_detail}")

        return Sample(
            "agent_workflow",
            True,
            (time.perf_counter() - start) * 1000,
            status_code=last_status,
            app_code=last_code,
            task_id=canvas_id,
            account=account.email,
            detail=compact_json(steps),
        )
    except Exception as exc:
        return Sample(
            "agent_workflow",
            False,
            (time.perf_counter() - start) * 1000,
            status_code=last_status,
            app_code=last_code,
            error=format_exception(exc),
            task_id=canvas_id,
            account=account.email,
            detail=compact_json(steps),
        )


async def worker(
    worker_id: int,
    queue: asyncio.Queue[str],
    results: list[Sample],
    accounts: list[Account],
    manager_accounts: list[Account],
    args: argparse.Namespace,
    dialog_id: str | None,
    needs_auth: bool,
    needs_qa: bool,
) -> None:
    limits = httpx.Limits(max_connections=max(args.concurrency * 2, 20), max_keepalive_connections=max(args.concurrency, 10))
    timeout = httpx.Timeout(args.timeout)
    async with httpx.AsyncClient(base_url=args.base_url.rstrip("/"), timeout=timeout, limits=limits, follow_redirects=False, trust_env=False) as client:
        account = accounts[worker_id % len(accounts)]
        auth = ""
        worker_dialog_id = dialog_id
        setup_login_needed = needs_auth and (not args.login_per_operation or (needs_qa and not worker_dialog_id))
        if setup_login_needed:
            try:
                auth, _, _ = await login(client, account)
            except Exception as exc:
                results.append(Sample("setup_login", False, 0.0, error=format_exception(exc), account=account.email))
                return
        if needs_qa and not worker_dialog_id:
            try:
                worker_dialog_id = await create_dialog(client, auth)
            except Exception as exc:
                results.append(Sample("setup_dialog", False, 0.0, error=format_exception(exc), account=account.email))
                return

        while True:
            try:
                scenario = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            try:
                if scenario == "login":
                    sample, refreshed_auth = await timed_login_with_auth(client, account)
                    if refreshed_auth:
                        auth = refreshed_auth
                elif scenario == "qa":
                    if not worker_dialog_id:
                        raise RuntimeError("QA scenario needs --dialog-id or a successfully created temporary dialog")
                    sample = await timed_qa(client, account, auth, args, worker_dialog_id)
                elif scenario == "docgen":
                    sample = await timed_docgen(client, account, auth, args)
                elif scenario == "manager_parse":
                    if not manager_accounts:
                        sample = Sample("manager_parse", False, 0.0, error="no department_manager accounts in accounts file")
                    else:
                        manager_account = manager_accounts[worker_id % len(manager_accounts)]
                        manager_auth, _, _ = await login(client, manager_account)
                        sample = await timed_manager_parse(client, manager_account, manager_auth, args)
                        if manager_account.email == account.email:
                            auth = manager_auth
                elif scenario == "page_nav":
                    sample = await timed_page_nav(client, account, auth, args)
                elif scenario == "agent_workflow":
                    sample = await timed_agent_workflow(client, account, auth, args)
                else:
                    sample = Sample(scenario, False, 0.0, error="unknown scenario")
                results.append(sample)
            finally:
                queue.task_done()


async def progress_reporter(queue: asyncio.Queue[str], results: list[Sample], total: int, interval: float) -> None:
    if interval <= 0:
        return
    started = time.perf_counter()
    while len(results) < total:
        await asyncio.sleep(interval)
        done = len([sample for sample in results if sample.scenario != "setup_login"])
        ok = len([sample for sample in results if sample.ok and sample.scenario != "setup_login"])
        failed = len([sample for sample in results if not sample.ok])
        elapsed = max(time.perf_counter() - started, 0.001)
        print(f"progress: done={done}/{total}, ok={ok}, failed={failed}, queued={queue.qsize()}, rate={done / elapsed:.2f}/s", flush=True)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


def summarize(samples: list[Sample], wall_seconds: float) -> dict[str, Any]:
    summary: dict[str, Any] = {"wall_seconds": wall_seconds, "scenarios": {}}
    for scenario in sorted({sample.scenario for sample in samples}):
        items = [sample for sample in samples if sample.scenario == scenario]
        latencies = [sample.elapsed_ms for sample in items]
        ok_count = sum(1 for sample in items if sample.ok)
        fail_count = len(items) - ok_count
        summary["scenarios"][scenario] = {
            "count": len(items),
            "ok": ok_count,
            "failed": fail_count,
            "rps": ok_count / wall_seconds if wall_seconds > 0 else 0,
            "avg_ms": statistics.mean(latencies) if latencies else 0,
            "min_ms": min(latencies) if latencies else 0,
            "p50_ms": percentile(latencies, 50),
            "p90_ms": percentile(latencies, 90),
            "p95_ms": percentile(latencies, 95),
            "p99_ms": percentile(latencies, 99),
            "max_ms": max(latencies) if latencies else 0,
        }
    return summary


def print_summary(summary: dict[str, Any], samples: list[Sample]) -> None:
    print("\nSummary")
    print(f"wall_seconds: {summary['wall_seconds']:.2f}")
    print("scenario         count      ok  failed      rps    avg_ms    p50_ms    p90_ms    p95_ms    p99_ms    max_ms")
    for scenario, row in summary["scenarios"].items():
        print(
            f"{scenario:<14}"
            f"{row['count']:>7}"
            f"{row['ok']:>8}"
            f"{row['failed']:>8}"
            f"{row['rps']:>9.2f}"
            f"{row['avg_ms']:>10.1f}"
            f"{row['p50_ms']:>10.1f}"
            f"{row['p90_ms']:>10.1f}"
            f"{row['p95_ms']:>10.1f}"
            f"{row['p99_ms']:>10.1f}"
            f"{row['max_ms']:>10.1f}"
        )

    failures = [sample for sample in samples if not sample.ok]
    if failures:
        print("\nFirst failures")
        for sample in failures[:10]:
            print(f"- {sample.scenario}: {sample.error[:300]}")


def print_guard_summary(guard_summary: dict[str, Any] | None) -> None:
    if not guard_summary:
        return
    print("\nGuard probes")
    print(
        f"count={guard_summary['count']}, ok={guard_summary['ok']}, "
        f"failed={guard_summary['failed']}, hard_failures={guard_summary['hard_failures']}"
    )
    print("target                         count      ok  failed   avail%    avg_ms    p95_ms    max_ms  failures")
    for target, row in guard_summary["targets"].items():
        failures = ",".join(f"{key}:{value}" for key, value in sorted(row["failure_kinds"].items())) or "-"
        print(
            f"{target:<30}"
            f"{row['count']:>7}"
            f"{row['ok']:>8}"
            f"{row['failed']:>8}"
            f"{row['availability'] * 100:>8.2f}"
            f"{row['avg_ms']:>10.1f}"
            f"{row['p95_ms']:>10.1f}"
            f"{row['max_ms']:>10.1f}"
            f"  {failures}"
        )


async def async_main() -> int:
    args = parse_args()
    accounts = load_accounts(args)
    manager_accounts = [account for account in accounts if account.role == "department_manager"]
    scenarios = parse_scenarios(args.scenarios)
    weights = parse_mix(args.mix, scenarios)
    plan = build_plan(args.total, weights)

    dialog_id = args.dialog_id

    queue: asyncio.Queue[str] = asyncio.Queue()
    for scenario in plan:
        queue.put_nowait(scenario)

    results: list[Sample] = []
    guard_samples: list[ProbeSample] = []
    started = time.perf_counter()
    needs_auth = bool({"qa", "docgen", "manager_parse", "page_nav", "agent_workflow"} & set(scenarios))
    needs_qa = "qa" in scenarios
    workers = [
        asyncio.create_task(worker(index, queue, results, accounts, manager_accounts, args, dialog_id, needs_auth, needs_qa))
        for index in range(max(1, args.concurrency))
    ]
    reporter = asyncio.create_task(progress_reporter(queue, results, args.total, args.progress_interval))
    guard_stop = asyncio.Event()
    guard_task: asyncio.Task | None = None
    if args.guard_probes:
        guard_task = asyncio.create_task(guard_probe_runner(args, guard_stop, guard_samples, started))
    await asyncio.gather(*workers)
    reporter.cancel()
    await asyncio.gather(reporter, return_exceptions=True)
    if guard_task:
        if args.guard_extra_seconds > 0:
            print(f"guard probes: continuing for {args.guard_extra_seconds:.1f}s after load workers finished", flush=True)
            await asyncio.sleep(args.guard_extra_seconds)
        guard_stop.set()
        await asyncio.gather(guard_task, return_exceptions=True)
    wall_seconds = time.perf_counter() - started

    summary = summarize(results, wall_seconds)
    guard_summary = summarize_guard_samples(guard_samples) if args.guard_probes else None
    print_summary(summary, results)
    print_guard_summary(guard_summary)

    if args.json_output:
        output = {
            "summary": summary,
            "samples": [asdict(sample) for sample in results],
            "guard_summary": guard_summary,
            "guard_samples": [asdict(sample) for sample in guard_samples],
        }
        json_output = Path(args.json_output)
        json_output.parent.mkdir(parents=True, exist_ok=True)
        json_output.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nwrote JSON output to {args.json_output}")

    if args.guard_output:
        guard_output = Path(args.guard_output)
        guard_output.parent.mkdir(parents=True, exist_ok=True)
        guard_output.write_text(
            json.dumps({"summary": guard_summary, "samples": [asdict(sample) for sample in guard_samples]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"wrote guard output to {args.guard_output}")

    has_failure = any(not sample.ok for sample in results)
    has_guard_failure = bool(guard_summary and guard_summary.get("hard_failures", 0) > 0)
    return 1 if (args.fail_on_error and has_failure) or (args.fail_on_guard_error and has_guard_failure) else 0


def main() -> int:
    try:
        return asyncio.run(async_main())
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
