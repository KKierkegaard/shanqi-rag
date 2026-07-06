#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

STAMP="${STAMP:-$(date +%Y%m%d-%H%M%S)}"
BASE_URL="${BASE_URL:-http://127.0.0.1}"
ACCOUNTS_FILE="${ACCOUNTS_FILE:-}"
EMAIL="${EMAIL:-1@1.com}"
PASSWORD="${PASSWORD:-123456}"
RESULT_DIR="${RESULT_DIR:-${REPO_ROOT}/reports/guarded-stability-test-${STAMP}}"
REPORT_FILE="${REPORT_FILE:-${RESULT_DIR}/guarded-stability-report.md}"

TOTAL="${TOTAL:-450}"
CONCURRENCY="${CONCURRENCY:-150}"
TIMEOUT="${TIMEOUT:-900}"
GUARD_INTERVAL="${GUARD_INTERVAL:-1}"
GUARD_TIMEOUT="${GUARD_TIMEOUT:-5}"
GUARD_EXTRA_SECONDS="${GUARD_EXTRA_SECONDS:-600}"
GUARD_MAIN_PORTS="${GUARD_MAIN_PORTS:-9385,9386,9380,9384}"
GUARD_HEAVY_PORTS="${GUARD_HEAVY_PORTS:-9383}"
NAV_ROUTES="${NAV_ROUTES:-/login,/knowledge,/chat,/agent,/agents,/doc-gen,/next-chats,/datasets,/files,/user-setting/profile}"
QA_QUESTION="${QA_QUESTION:-请用一句话回答：这是一次 RAGFlow 稳定性守护压测请求吗？}"
DOC_TOPIC="${DOC_TOPIC:-RAGFlow guarded stability load test document}"
AGENT_WORKFLOW_INPUT="${AGENT_WORKFLOW_INPUT:-智能体工作流稳定性压测：请输出本次输入参数。}"

cd "${REPO_ROOT}"
mkdir -p "${RESULT_DIR}"

if command -v uv >/dev/null 2>&1; then
  PYTHON_CMD=(uv run python)
elif [[ -x "${REPO_ROOT}/uv" ]]; then
  PYTHON_CMD=("${REPO_ROOT}/uv" run python)
else
  PYTHON_CMD=(python)
fi

COMMON_ARGS=(
  --base-url "${BASE_URL}"
  --scenarios login,qa,docgen,agent_workflow,page_nav
  --mix login=1,qa=1,docgen=1,agent_workflow=1,page_nav=1
  --qa-question "${QA_QUESTION}"
  --doc-topic "${DOC_TOPIC}"
  --agent-workflow-run
  --agent-workflow-input "${AGENT_WORKFLOW_INPUT}"
  --total "${TOTAL}"
  --concurrency "${CONCURRENCY}"
  --timeout "${TIMEOUT}"
  --nav-routes "${NAV_ROUTES}"
  --json-output "${RESULT_DIR}/guarded_combined_load.json"
  --guard-output "${RESULT_DIR}/guarded_probes.json"
  --guard-probes
  --guard-interval "${GUARD_INTERVAL}"
  --guard-timeout "${GUARD_TIMEOUT}"
  --guard-extra-seconds "${GUARD_EXTRA_SECONDS}"
  --guard-main-ports "${GUARD_MAIN_PORTS}"
  --guard-heavy-ports "${GUARD_HEAVY_PORTS}"
  --fail-on-guard-error
)

if [[ -n "${ACCOUNTS_FILE}" ]]; then
  COMMON_ARGS+=(--accounts-file "${ACCOUNTS_FILE}")
else
  COMMON_ARGS+=(--email "${EMAIL}" --password "${PASSWORD}")
fi

START_EPOCH="$(date +%s)"
(
  while true; do
    date '+===== %F %T ====='
    docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.BlockIO}}' || true
    sleep 5
  done
) >"${RESULT_DIR}/docker-stats.log" 2>&1 &
STATS_PID="$!"
cleanup() {
  kill "${STATS_PID}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

"${PYTHON_CMD[@]}" tools/concurrency_load_test.py "${COMMON_ARGS[@]}"

cleanup
trap - EXIT

docker compose -f docker/docker-compose.yml ps >"${RESULT_DIR}/docker-compose-ps.txt" 2>&1 || true
docker logs --since "${START_EPOCH}" docker-rag-gpu-1 >"${RESULT_DIR}/ragflow-container.log" 2>&1 || true

"${PYTHON_CMD[@]}" tools/generate_concurrency_report.py \
  --result-dir "${RESULT_DIR}" \
  --accounts-file "${ACCOUNTS_FILE:-${EMAIL}}" \
  --docker-log "${RESULT_DIR}/ragflow-container.log" \
  --output "${REPORT_FILE}" \
  --title "RAGFlow 登录链路守护稳定性压测报告"

echo "Result dir: ${RESULT_DIR}"
echo "Report: ${REPORT_FILE}"
