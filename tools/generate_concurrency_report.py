#!/usr/bin/env python3
"""Generate a Markdown report from RAGFlow concurrency load-test JSON files."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a concurrency test report.")
    parser.add_argument("--result-dir", required=True, help="Directory containing load-test JSON files.")
    parser.add_argument("--output", required=True, help="Markdown report output path.")
    parser.add_argument("--accounts-file", default="", help="Accounts CSV used by the test.")
    parser.add_argument("--docker-log", default="", help="Captured Docker log file path.")
    parser.add_argument("--title", default="RAGFlow 并发压测报告", help="Report title.")
    return parser.parse_args()


def load_results(result_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    rows = []
    for path in sorted(result_dir.glob("*.json")):
        try:
            rows.append((path, json.loads(path.read_text(encoding="utf-8"))))
        except Exception as exc:
            rows.append((path, {"summary": {"wall_seconds": 0, "scenarios": {}}, "samples": [], "load_error": str(exc)}))
    return rows


def fmt_ms(value: float) -> str:
    return f"{value:.1f} ms"


def write_samples_csv(result_dir: Path, results: list[tuple[Path, dict[str, Any]]]) -> Path:
    csv_path = result_dir / "all_samples.csv"
    fields = ["case", "scenario", "ok", "elapsed_ms", "status_code", "app_code", "account", "task_id", "error", "detail"]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for path, data in results:
            for sample in data.get("samples", []):
                writer.writerow({field: sample.get(field, "") for field in fields} | {"case": path.stem})
    return csv_path


def write_guard_samples_csv(result_dir: Path, results: list[tuple[Path, dict[str, Any]]]) -> Path:
    csv_path = result_dir / "all_guard_samples.csv"
    fields = ["case", "target", "url", "ok", "elapsed_ms", "status_code", "failure_kind", "error", "at_seconds"]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for path, data in results:
            for sample in data.get("guard_samples", []):
                writer.writerow({field: sample.get(field, "") for field in fields} | {"case": path.stem})
    return csv_path


def render_report(args: argparse.Namespace, results: list[tuple[Path, dict[str, Any]]], samples_csv: Path) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines: list[str] = [
        f"# {args.title}",
        "",
        f"- 生成时间: {now}",
        f"- 结果目录: `{args.result_dir}`",
        f"- 账号文件: `{args.accounts_file or '未提供'}`",
        f"- 全量样本 CSV: `{samples_csv}`",
        f"- Docker 日志: `{args.docker_log or '未采集'}`",
        "",
        "## 结论汇总",
        "",
    ]
    guard_samples_csv = write_guard_samples_csv(Path(args.result_dir), results)
    lines.insert(6, f"- 守护探针 CSV: `{guard_samples_csv}`")

    total = ok = failed = 0
    guard_total = guard_ok = guard_failed = guard_hard_failed = 0
    for _, data in results:
        for row in data.get("summary", {}).get("scenarios", {}).values():
            total += int(row.get("count", 0))
            ok += int(row.get("ok", 0))
            failed += int(row.get("failed", 0))
        guard_summary = data.get("guard_summary") or {}
        guard_total += int(guard_summary.get("count", 0) or 0)
        guard_ok += int(guard_summary.get("ok", 0) or 0)
        guard_failed += int(guard_summary.get("failed", 0) or 0)
        guard_hard_failed += int(guard_summary.get("hard_failures", 0) or 0)
    pass_rate = (ok / total * 100) if total else 0
    guard_availability = (guard_ok / guard_total * 100) if guard_total else 0
    lines.append(f"- 总请求样本: {total}")
    lines.append(f"- 成功: {ok}")
    lines.append(f"- 失败: {failed}")
    lines.append(f"- 成功率: {pass_rate:.2f}%")
    if guard_total:
        lines.append(f"- 登录链路守护探针: {guard_total} 次，成功 {guard_ok} 次，失败 {guard_failed} 次，可用率 {guard_availability:.2f}%")
        lines.append(f"- 守护硬失败: {guard_hard_failed} 次（timeout、connection_error、HTTP 502/503/504 均计入硬失败）")
    lines.append("")

    lines.extend(
        [
            "## 登录链路守护标准",
            "",
            "- 并发请求执行期间，持续探测首页 `/`、主 API `/v1/system/ping`、登录前置接口 `/v1/user/login/channels`。",
            "- 如果配置了直连端口，还会分别探测 `9380/9384` 主 API 和 `9383` 重接口，识别“端口存在但业务不返回”的假存活。",
            "- HTTP 502/503/504、连接失败、超时均记为硬失败；出现硬失败时，不能再判断为“前端不会网络错误”。",
            "",
        ]
    )

    guard_cases = [(path, data.get("guard_summary") or {}) for path, data in results if data.get("guard_summary")]
    if guard_cases:
        lines.extend(
            [
                "## 登录链路守护结果",
                "",
                "| 用例 | 探针次数 | 成功 | 失败 | 硬失败 | 目标 | 可用率 | 状态分布 | 失败类型 | 最大耗时 |",
                "|---|---:|---:|---:|---:|---|---:|---|---|---:|",
            ]
        )
        for path, guard_summary in guard_cases:
            for target, row in (guard_summary.get("targets") or {}).items():
                status_codes = json.dumps(row.get("status_codes") or {}, ensure_ascii=False)
                failure_kinds = json.dumps(row.get("failure_kinds") or {}, ensure_ascii=False)
                hard_for_target = sum((row.get("failure_kinds") or {}).get(kind, 0) for kind in ("timeout", "connection_error", "http_502", "http_503", "http_504"))
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            path.stem,
                            str(row.get("count", 0)),
                            str(row.get("ok", 0)),
                            str(row.get("failed", 0)),
                            str(hard_for_target),
                            target,
                            f"{float(row.get('availability', 0) or 0) * 100:.2f}%",
                            f"`{status_codes}`",
                            f"`{failure_kinds}`",
                            fmt_ms(float(row.get("max_ms", 0) or 0)),
                        ]
                    )
                    + " |"
                )
        lines.append("")

    lines.extend(
        [
            "## HTTP 状态与 502/504",
            "",
            "| 用例 | 总样本 | HTTP状态分布 | 502/504 数量 | 失败原因聚合 |",
            "|---|---:|---|---:|---|",
        ]
    )
    for path, data in results:
        status_counter: Counter[str] = Counter()
        gateway_errors = 0
        failure_counter: Counter[str] = Counter()
        samples = data.get("samples", [])
        for sample in samples:
            status = sample.get("status_code")
            if status is not None:
                status_counter[str(status)] += 1
                if int(status) in (502, 504):
                    gateway_errors += 1
            if not sample.get("ok"):
                failure_counter[str(sample.get("error") or "")[:160]] += 1
        failure_text = "无"
        if failure_counter:
            failure_text = "<br>".join(f"{count} x {reason}" for reason, count in failure_counter.most_common(5))
        lines.append(
            f"| {path.stem} | {len(samples)} | `{json.dumps(dict(status_counter), ensure_ascii=False)}` | {gateway_errors} | {failure_text} |"
        )
    lines.append("")

    lines.extend(
        [
            "## 场景指标",
            "",
            "| 用例 | 场景 | 样本数 | 成功 | 失败 | 总耗时 | RPS | 平均耗时 | P50 | P90 | P95 | P99 | 最大耗时 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for path, data in results:
        summary = data.get("summary", {})
        wall = float(summary.get("wall_seconds", 0) or 0)
        for scenario, row in summary.get("scenarios", {}).items():
            lines.append(
                "| "
                + " | ".join(
                    [
                        path.stem,
                        scenario,
                        str(row.get("count", 0)),
                        str(row.get("ok", 0)),
                        str(row.get("failed", 0)),
                        f"{wall:.2f}s",
                        f"{float(row.get('rps', 0) or 0):.2f}",
                        fmt_ms(float(row.get("avg_ms", 0) or 0)),
                        fmt_ms(float(row.get("p50_ms", 0) or 0)),
                        fmt_ms(float(row.get("p90_ms", 0) or 0)),
                        fmt_ms(float(row.get("p95_ms", 0) or 0)),
                        fmt_ms(float(row.get("p99_ms", 0) or 0)),
                        fmt_ms(float(row.get("max_ms", 0) or 0)),
                    ]
                )
                + " |"
            )
    lines.append("")

    failures = []
    for path, data in results:
        for sample in data.get("samples", []):
            if not sample.get("ok"):
                failures.append((path.stem, sample))
    lines.extend(["## 失败详情", ""])
    if failures:
        for case, sample in failures[:100]:
            lines.append(
                f"- `{case}` / `{sample.get('scenario')}` / `{sample.get('account', '')}`: "
                f"{sample.get('error', '')}"
            )
        if len(failures) > 100:
            lines.append(f"- 其余 {len(failures) - 100} 条失败见 `{samples_csv}`")
    else:
        lines.append("- 未发现失败样本。")
    lines.append("")

    lines.extend(["## 问答与文档生成明细", ""])
    for path, data in results:
        qa_samples = [s for s in data.get("samples", []) if s.get("scenario") == "qa"]
        doc_samples = [s for s in data.get("samples", []) if s.get("scenario") == "docgen"]
        if qa_samples or doc_samples:
            lines.append(f"### {path.stem}")
            lines.append("")
            if qa_samples:
                lines.append(f"- 问答请求: {len(qa_samples)} 条，成功 {sum(1 for s in qa_samples if s.get('ok'))} 条。")
            if doc_samples:
                ok_doc = [s for s in doc_samples if s.get("ok")]
                task_ids = [s.get("task_id", "") for s in ok_doc if s.get("task_id")]
                lines.append(f"- 文档生成请求: {len(doc_samples)} 条，成功 {len(ok_doc)} 条。")
                if task_ids:
                    shown = ", ".join(f"`{task_id}`" for task_id in task_ids[:20])
                    suffix = f"，其余 {len(task_ids) - 20} 个见 CSV/JSON" if len(task_ids) > 20 else ""
                    lines.append(f"- 文档生成 task_id: {shown}{suffix}")
            lines.append(f"- 原始 JSON: `{path}`")
            lines.append("")

    lines.extend(["## 页面跳转明细", ""])
    page_cases = []
    for path, data in results:
        page_samples = [s for s in data.get("samples", []) if s.get("scenario") == "page_nav"]
        if page_samples:
            page_cases.append((path, page_samples))
    if page_cases:
        for path, samples in page_cases:
            ok_count = sum(1 for sample in samples if sample.get("ok"))
            lines.append(f"- `{path.stem}`: 页面跳转样本 {len(samples)} 条，成功 {ok_count} 条，详细每步路由/API 见 JSON 字段 `detail` 和 `{samples_csv}`。")
    else:
        lines.append("- 本次结果中没有 page_nav 样本。")
    lines.append("")

    lines.extend(["## 智能体工作流明细", ""])
    workflow_cases = []
    for path, data in results:
        workflow_samples = [s for s in data.get("samples", []) if s.get("scenario") == "agent_workflow"]
        if workflow_samples:
            workflow_cases.append((path, workflow_samples))
    if workflow_cases:
        for path, samples in workflow_cases:
            ok_count = sum(1 for sample in samples if sample.get("ok"))
            canvas_ids = [sample.get("task_id", "") for sample in samples if sample.get("ok") and sample.get("task_id")]
            lines.append(f"- `{path.stem}`: 智能体工作流样本 {len(samples)} 条，成功 {ok_count} 条。")
            if canvas_ids:
                shown = ", ".join(f"`{canvas_id}`" for canvas_id in canvas_ids[:20])
                suffix = f"，其余 {len(canvas_ids) - 20} 个见 CSV/JSON" if len(canvas_ids) > 20 else ""
                lines.append(f"- 已创建/运行 workflow id: {shown}{suffix}")
            lines.append(f"- 详细模板列表、保存、运行 SSE 子步骤见 JSON 字段 `detail` 和 `{samples_csv}`。")
    else:
        lines.append("- 本次结果中没有 agent_workflow 样本。")
    lines.append("")

    lines.extend(
        [
            "## 日志说明",
            "",
            "- 每个 `*.json` 文件包含 `summary` 和逐请求 `samples`。",
            "- `all_samples.csv` 合并了所有请求，包含账号、耗时、状态码、应用 code、task_id、错误和页面跳转子步骤。",
            "- Docker 日志文件用于排查服务端异常、模型调用、文档解析和文档生成后台任务。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    result_dir = Path(args.result_dir)
    results = load_results(result_dir)
    samples_csv = write_samples_csv(result_dir, results)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_report(args, results, samples_csv), encoding="utf-8")
    print(f"wrote report to {output}")
    print(f"wrote samples csv to {samples_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
