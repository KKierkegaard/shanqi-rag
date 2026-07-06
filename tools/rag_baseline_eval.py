#!/usr/bin/env python3
"""Run a lightweight RAGFlow retrieval baseline from a golden set.

The runner is intentionally retrieval-first. In the pre-data stage it can run
with --dry-run to validate schemas, freeze config, and produce a report shape.
When a dataset is available, provide an API key and dataset IDs to call
/api/v1/retrieval and compute evidence metrics.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import os
import shutil
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "evals" / "rag_baseline" / "baseline_config.json"
DEFAULT_GOLDEN = REPO_ROOT / "evals" / "rag_baseline" / "golden_set.smoke.jsonl"

REQUIRED_CASE_FIELDS = {
    "id": str,
    "question": str,
    "dataset_tags": list,
    "expected_doc_ids": list,
    "expected_chunk_ids": list,
    "must_include": list,
    "must_not_include": list,
    "answer_type": str,
    "difficulty": str,
    "owner": str,
    "notes": str,
}
ANSWER_TYPES = {"fact", "procedure", "comparison", "refusal", "other"}
DIFFICULTIES = {"smoke", "normal", "hard"}


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_jsonl(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    cases: list[dict[str, Any]] = []
    errors: list[str] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {line_no}: invalid JSON: {exc}")
                continue
            if not isinstance(obj, dict):
                errors.append(f"line {line_no}: case must be a JSON object")
                continue
            case_errors = validate_case(obj, line_no)
            errors.extend(case_errors)
            cases.append(obj)
    return cases, errors


def validate_case(case: dict[str, Any], line_no: int) -> list[str]:
    errors: list[str] = []
    for field, expected_type in REQUIRED_CASE_FIELDS.items():
        if field not in case:
            errors.append(f"line {line_no}: missing required field '{field}'")
            continue
        if not isinstance(case[field], expected_type):
            errors.append(
                f"line {line_no}: field '{field}' must be {expected_type.__name__}"
            )
    if case.get("answer_type") not in ANSWER_TYPES:
        errors.append(f"line {line_no}: unsupported answer_type '{case.get('answer_type')}'")
    if case.get("difficulty") not in DIFFICULTIES:
        errors.append(f"line {line_no}: unsupported difficulty '{case.get('difficulty')}'")
    if isinstance(case.get("id"), str) and not case["id"].strip():
        errors.append(f"line {line_no}: id cannot be empty")
    if isinstance(case.get("question"), str) and not case["question"].strip():
        errors.append(f"line {line_no}: question cannot be empty")
    return errors


def require_config(config: dict[str, Any]) -> None:
    missing = []
    for key in ("api", "datasets", "retrieval", "quality_gates", "protected_config_keys"):
        if key not in config:
            missing.append(key)
    if missing:
        raise SystemExit(f"Config missing required section(s): {', '.join(missing)}")
    if not isinstance(config["protected_config_keys"], list):
        raise SystemExit("Config protected_config_keys must be a list")


def get_by_path(data: dict[str, Any], dotted_path: str) -> Any:
    cur: Any = data
    for part in dotted_path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return {"__missing__": dotted_path}
        cur = cur[part]
    return cur


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_short(value: Any) -> str:
    return hashlib.sha256(stable_json(value).encode("utf-8")).hexdigest()[:16]


def protected_snapshot(config: dict[str, Any]) -> dict[str, Any]:
    protected = {
        key: get_by_path(config, key)
        for key in config.get("protected_config_keys", [])
    }
    return {
        "protected_config": protected,
        "protected_config_hash": sha256_short(protected),
    }


def compare_protected_config(
    current: dict[str, Any],
    reference_config: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if reference_config is None:
        return []
    current_snapshot = protected_snapshot(current)["protected_config"]
    reference_snapshot = protected_snapshot(reference_config)["protected_config"]
    drift: list[dict[str, Any]] = []
    for key in sorted(set(current_snapshot) | set(reference_snapshot)):
        if current_snapshot.get(key) != reference_snapshot.get(key):
            drift.append(
                {
                    "key": key,
                    "current": current_snapshot.get(key),
                    "reference": reference_snapshot.get(key),
                }
            )
    return drift


def parse_dataset_ids(values: list[str] | None) -> list[str]:
    if not values:
        return []
    ids: list[str] = []
    for value in values:
        for item in value.split(","):
            item = item.strip()
            if item:
                ids.append(item)
    return ids


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    if len(values) == 1:
        return values[0]
    index = (len(values) - 1) * pct
    lower = int(index)
    upper = min(lower + 1, len(values) - 1)
    weight = index - lower
    return values[lower] * (1 - weight) + values[upper] * weight


def build_payload(
    config: dict[str, Any],
    case: dict[str, Any],
    dataset_ids_override: list[str],
) -> dict[str, Any]:
    retrieval = config["retrieval"]
    datasets = config["datasets"]
    dataset_ids = dataset_ids_override or datasets.get("dataset_ids") or []
    document_ids = datasets.get("document_ids") or []
    payload: dict[str, Any] = {
        "dataset_ids": dataset_ids,
        "question": case["question"],
        "page": retrieval.get("page", 1),
        "page_size": retrieval.get("page_size", 10),
        "similarity_threshold": retrieval.get("similarity_threshold", 0.2),
        "vector_similarity_weight": retrieval.get("vector_similarity_weight", 0.3),
        "top_k": retrieval.get("top_k", 1024),
        "highlight": True,
    }
    if document_ids:
        payload["document_ids"] = document_ids
    for optional_key in (
        "rerank_id",
        "use_kg",
        "toc_enhance",
        "keyword",
        "cross_languages",
    ):
        value = retrieval.get(optional_key)
        if value not in ("", None, [], {}):
            payload[optional_key] = value
    return payload


def post_json(url: str, api_key: str, payload: dict[str, Any], timeout: int) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return {
                "http_status": response.status,
                "body": json.loads(raw) if raw else {},
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body_obj: Any = json.loads(raw)
        except json.JSONDecodeError:
            body_obj = {"raw": raw}
        return {"http_status": exc.code, "body": body_obj}


def extract_chunks(response_body: dict[str, Any]) -> list[dict[str, Any]]:
    data = response_body.get("data")
    if not isinstance(data, dict):
        return []
    chunks = data.get("chunks")
    if not isinstance(chunks, list):
        return []
    return [chunk for chunk in chunks if isinstance(chunk, dict)]


def score_retrieval(case: dict[str, Any], chunks: list[dict[str, Any]]) -> dict[str, Any]:
    expected_chunk_ids = set(case.get("expected_chunk_ids") or [])
    expected_doc_ids = set(case.get("expected_doc_ids") or [])
    chunk_ids = [str(c.get("id") or c.get("chunk_id") or "") for c in chunks]
    doc_ids = [str(c.get("document_id") or c.get("doc_id") or "") for c in chunks]
    content = "\n".join(str(c.get("content") or c.get("content_with_weight") or "") for c in chunks)

    first_chunk_hit_rank = None
    if expected_chunk_ids:
        for index, chunk_id in enumerate(chunk_ids, start=1):
            if chunk_id in expected_chunk_ids:
                first_chunk_hit_rank = index
                break

    first_doc_hit_rank = None
    if expected_doc_ids:
        for index, doc_id in enumerate(doc_ids, start=1):
            if doc_id in expected_doc_ids:
                first_doc_hit_rank = index
                break

    must_include = case.get("must_include") or []
    must_not_include = case.get("must_not_include") or []
    return {
        "chunk_hit": None if not expected_chunk_ids else first_chunk_hit_rank is not None,
        "doc_hit": None if not expected_doc_ids else first_doc_hit_rank is not None,
        "chunk_mrr": None if first_chunk_hit_rank is None else 1.0 / first_chunk_hit_rank,
        "doc_mrr": None if first_doc_hit_rank is None else 1.0 / first_doc_hit_rank,
        "must_include_hits": [text for text in must_include if text in content],
        "must_not_include_violations": [text for text in must_not_include if text in content],
    }


def run_cases(
    config: dict[str, Any],
    cases: list[dict[str, Any]],
    *,
    dry_run: bool,
    base_url: str,
    api_key: str,
    dataset_ids_override: list[str],
) -> list[dict[str, Any]]:
    endpoint = config["api"].get("retrieval_path", "/api/v1/retrieval")
    url = base_url.rstrip("/") + endpoint
    timeout = int(config["api"].get("timeout_seconds", 60))
    results: list[dict[str, Any]] = []

    for case in cases:
        payload = build_payload(config, case, dataset_ids_override)
        if dry_run:
            results.append(
                {
                    "case_id": case["id"],
                    "status": "skipped",
                    "reason": "dry_run",
                    "payload": payload,
                    "chunks": [],
                    "latency_ms": None,
                    "scores": score_retrieval(case, []),
                }
            )
            continue

        if not payload["dataset_ids"]:
            results.append(
                {
                    "case_id": case["id"],
                    "status": "failed",
                    "reason": "missing dataset_ids",
                    "payload": payload,
                    "chunks": [],
                    "latency_ms": None,
                    "scores": score_retrieval(case, []),
                }
            )
            continue

        started = time.perf_counter()
        try:
            response = post_json(url, api_key, payload, timeout)
            latency_ms = (time.perf_counter() - started) * 1000
            body = response.get("body") or {}
            chunks = extract_chunks(body if isinstance(body, dict) else {})
            app_code = body.get("code") if isinstance(body, dict) else None
            ok = response.get("http_status", 0) < 400 and app_code in (0, None)
            results.append(
                {
                    "case_id": case["id"],
                    "status": "passed" if ok else "failed",
                    "reason": "" if ok else body.get("message", "retrieval request failed"),
                    "http_status": response.get("http_status"),
                    "app_code": app_code,
                    "payload": payload,
                    "chunks": chunks,
                    "latency_ms": latency_ms,
                    "scores": score_retrieval(case, chunks),
                }
            )
        except Exception as exc:  # noqa: BLE001 - report collection should continue.
            latency_ms = (time.perf_counter() - started) * 1000
            results.append(
                {
                    "case_id": case["id"],
                    "status": "failed",
                    "reason": repr(exc),
                    "payload": payload,
                    "chunks": [],
                    "latency_ms": latency_ms,
                    "scores": score_retrieval(case, []),
                }
            )

    return results


def aggregate_metrics(
    cases: list[dict[str, Any]],
    schema_errors: list[str],
    results: list[dict[str, Any]],
    config_drift: list[dict[str, Any]],
    dry_run: bool,
) -> dict[str, Any]:
    executed = [r for r in results if r["status"] != "skipped"]
    passed = [r for r in executed if r["status"] == "passed"]
    empty = [r for r in passed if not r.get("chunks")]
    latencies = [float(r["latency_ms"]) for r in passed if r.get("latency_ms") is not None]

    chunk_annotated = [
        r for r, c in zip(results, cases, strict=False)
        if c.get("expected_chunk_ids")
    ]
    doc_annotated = [
        r for r, c in zip(results, cases, strict=False)
        if c.get("expected_doc_ids")
    ]

    chunk_hits = [
        r["scores"]["chunk_hit"]
        for r in chunk_annotated
        if r["scores"]["chunk_hit"] is not None
    ]
    doc_hits = [
        r["scores"]["doc_hit"]
        for r in doc_annotated
        if r["scores"]["doc_hit"] is not None
    ]
    chunk_mrrs = [
        r["scores"]["chunk_mrr"]
        for r in chunk_annotated
        if r["scores"]["chunk_mrr"] is not None
    ]
    doc_mrrs = [
        r["scores"]["doc_mrr"]
        for r in doc_annotated
        if r["scores"]["doc_mrr"] is not None
    ]

    return {
        "dry_run": dry_run,
        "total_cases": len(cases),
        "schema_validation_failures": len(schema_errors),
        "cases_executed": len(executed),
        "cases_skipped": len(results) - len(executed),
        "run_success_rate": 1.0 if not executed else len(passed) / len(executed),
        "retrieval_api_success_rate": None if not executed else len(passed) / len(executed),
        "empty_result_rate": None if not passed else len(empty) / len(passed),
        "chunk_recall_at_k": None if not chunk_hits else sum(bool(x) for x in chunk_hits) / len(chunk_hits),
        "doc_recall_at_k": None if not doc_hits else sum(bool(x) for x in doc_hits) / len(doc_hits),
        "chunk_mrr": None if not chunk_mrrs else statistics.mean(chunk_mrrs),
        "doc_mrr": None if not doc_mrrs else statistics.mean(doc_mrrs),
        "latency_ms_p50": percentile(latencies, 0.50),
        "latency_ms_p95": percentile(latencies, 0.95),
        "config_drift_items": len(config_drift),
    }


def evaluate_gates(metrics: dict[str, Any], gates: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if metrics["schema_validation_failures"] > gates.get("max_schema_validation_failures", 0):
        failures.append("schema_validation_failures exceeds gate")
    if metrics["config_drift_items"] > gates.get("max_config_drift_items", 0):
        failures.append("config_drift_items exceeds gate")
    if metrics["cases_executed"] > 0:
        min_success = gates.get("min_run_success_rate", 1.0)
        if metrics["run_success_rate"] < min_success:
            failures.append("run_success_rate below gate")
        max_empty = gates.get("max_empty_result_rate")
        if max_empty is not None and metrics["empty_result_rate"] is not None:
            if metrics["empty_result_rate"] > max_empty:
                failures.append("empty_result_rate exceeds gate")
    return failures


def make_output_dir(path: Path | None) -> Path:
    if path is not None:
        path.mkdir(parents=True, exist_ok=True)
        return path
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = REPO_ROOT / "reports" / f"eval-baseline-{stamp}"
    out.mkdir(parents=True, exist_ok=False)
    return out


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True))
            f.write("\n")


def write_failures(
    path: Path,
    schema_errors: list[str],
    results: list[dict[str, Any]],
    config_drift: list[dict[str, Any]],
    gate_failures: list[str],
) -> None:
    lines = ["# RAG baseline failures", ""]
    if not any([schema_errors, config_drift, gate_failures, [r for r in results if r["status"] == "failed"]]):
        lines.append("No failures recorded.")
    if schema_errors:
        lines.extend(["## Schema validation", ""])
        lines.extend(f"- {err}" for err in schema_errors)
    if config_drift:
        lines.extend(["", "## Config drift", ""])
        for item in config_drift:
            lines.append(f"- `{item['key']}` changed")
    failed_results = [r for r in results if r["status"] == "failed"]
    if failed_results:
        lines.extend(["", "## Retrieval failures", ""])
        for result in failed_results:
            lines.append(f"- `{result['case_id']}`: {result.get('reason')}")
    if gate_failures:
        lines.extend(["", "## Gate failures", ""])
        lines.extend(f"- {failure}" for failure in gate_failures)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_report_markdown(
    path: Path,
    metrics: dict[str, Any],
    protected: dict[str, Any],
    gate_failures: list[str],
) -> None:
    lines = [
        "# RAG baseline evaluation report",
        "",
        f"- Dry run: `{metrics['dry_run']}`",
        f"- Total cases: `{metrics['total_cases']}`",
        f"- Cases executed: `{metrics['cases_executed']}`",
        f"- Schema validation failures: `{metrics['schema_validation_failures']}`",
        f"- Config drift items: `{metrics['config_drift_items']}`",
        f"- Protected config hash: `{protected['protected_config_hash']}`",
        f"- Gate status: `{'failed' if gate_failures else 'passed'}`",
        "",
        "## Key metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    for key in (
        "run_success_rate",
        "retrieval_api_success_rate",
        "empty_result_rate",
        "chunk_recall_at_k",
        "doc_recall_at_k",
        "chunk_mrr",
        "doc_mrr",
        "latency_ms_p50",
        "latency_ms_p95",
    ):
        lines.append(f"| `{key}` | `{metrics.get(key)}` |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--golden-set", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--base-url", default=os.getenv("RAGFLOW_BASE_URL"))
    parser.add_argument("--api-key", default=os.getenv("RAGFLOW_API_KEY"))
    parser.add_argument("--dataset-id", action="append", help="Dataset ID. Can be repeated or comma-separated.")
    parser.add_argument("--reference-config", type=Path, help="Compare protected config fields against this config.")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and emit report without calling RAGFlow.")
    parser.add_argument("--fail-on-gate", action="store_true", help="Return non-zero when quality gates fail.")
    args = parser.parse_args()

    config = read_json(args.config)
    require_config(config)
    base_url = args.base_url or config["api"].get("base_url") or "http://127.0.0.1:9380"
    dataset_ids_override = parse_dataset_ids(args.dataset_id)
    if dataset_ids_override:
        config = copy.deepcopy(config)
        config["datasets"]["dataset_ids"] = dataset_ids_override

    reference_config = read_json(args.reference_config) if args.reference_config else None
    cases, schema_errors = read_jsonl(args.golden_set)
    protected = protected_snapshot(config)
    config_drift = compare_protected_config(config, reference_config)

    if not args.dry_run and not args.api_key:
        raise SystemExit("RAGFLOW_API_KEY or --api-key is required unless --dry-run is set")

    results = run_cases(
        config,
        cases,
        dry_run=args.dry_run,
        base_url=base_url,
        api_key=args.api_key or "",
        dataset_ids_override=[],
    )
    metrics = aggregate_metrics(cases, schema_errors, results, config_drift, args.dry_run)
    gate_failures = evaluate_gates(metrics, config["quality_gates"])
    output_dir = make_output_dir(args.output_dir)

    write_json(output_dir / "config.json", config)
    shutil.copyfile(args.golden_set, output_dir / "golden_set.jsonl")
    write_json(output_dir / "protected_config.json", protected)
    write_json(output_dir / "metrics.json", metrics)
    write_json(output_dir / "config_drift.json", config_drift)
    write_jsonl(output_dir / "retrieval_results.jsonl", results)
    write_failures(output_dir / "failures.md", schema_errors, results, config_drift, gate_failures)
    write_report_markdown(output_dir / "baseline_report.md", metrics, protected, gate_failures)

    print(f"Report written to: {output_dir}")
    print(f"Protected config hash: {protected['protected_config_hash']}")
    print(f"Gate status: {'failed' if gate_failures else 'passed'}")
    if gate_failures and args.fail_on_gate:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
