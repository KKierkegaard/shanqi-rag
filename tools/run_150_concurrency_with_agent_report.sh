#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

STAMP="${STAMP:-$(date +%Y%m%d-%H%M%S)}"
BASE_URL="${BASE_URL:-http://127.0.0.1}"
PASSWORD="${PASSWORD:-123456}"
PREFIX="${PREFIX:-loadtest-150}"
DOMAIN="${DOMAIN:-example.test}"
MANAGERS="${MANAGERS:-75}"
USERS="${USERS:-75}"
RESULT_DIR="${RESULT_DIR:-${REPO_ROOT}/reports/concurrency-load-test-${STAMP}}"
ACCOUNTS_FILE="${ACCOUNTS_FILE:-${RESULT_DIR}/accounts_150.csv}"
REPORT_FILE="${REPORT_FILE:-${RESULT_DIR}/concurrency-test-report-detailed.md}"
DOCKER_LOG_FILE="${DOCKER_LOG_FILE:-${RESULT_DIR}/ragflow-container.log}"
DOCKER_STATS_FILE="${DOCKER_STATS_FILE:-${RESULT_DIR}/docker-stats.log}"
WAIT_SECONDS="${WAIT_SECONDS:-300}"

LOGIN_TOTAL="${LOGIN_TOTAL:-150}"
LOGIN_CONCURRENCY="${LOGIN_CONCURRENCY:-150}"
QA_TOTAL="${QA_TOTAL:-100}"
QA_CONCURRENCY="${QA_CONCURRENCY:-100}"
DOCGEN_TOTAL="${DOCGEN_TOTAL:-100}"
DOCGEN_CONCURRENCY="${DOCGEN_CONCURRENCY:-100}"
AGENT_WORKFLOW_TOTAL="${AGENT_WORKFLOW_TOTAL:-100}"
AGENT_WORKFLOW_CONCURRENCY="${AGENT_WORKFLOW_CONCURRENCY:-100}"
PAGE_NAV_TOTAL="${PAGE_NAV_TOTAL:-150}"
PAGE_NAV_CONCURRENCY="${PAGE_NAV_CONCURRENCY:-150}"
COMBINED_TOTAL="${COMBINED_TOTAL:-450}"
COMBINED_CONCURRENCY="${COMBINED_CONCURRENCY:-150}"
GUARD_INTERVAL="${GUARD_INTERVAL:-1}"
GUARD_TIMEOUT="${GUARD_TIMEOUT:-5}"
GUARD_MAIN_PORTS="${GUARD_MAIN_PORTS:-9385,9386,9380,9384}"
GUARD_HEAVY_PORTS="${GUARD_HEAVY_PORTS:-9383}"
GUARD_EXTRA_SECONDS="${GUARD_EXTRA_SECONDS:-180}"

DOC_TYPE="${DOC_TYPE:-a1}"
DOC_TOPIC="${DOC_TOPIC:-150 user concurrent document generation load test with agent workflow}"
QA_QUESTION="${QA_QUESTION:-请用一句话回答：这是一次 RAGFlow 150 人并发压测中的问答请求吗？}"
AGENT_WORKFLOW_INPUT="${AGENT_WORKFLOW_INPUT:-智能体工作流并发压测：请输出本次输入参数。}"
NAV_ROUTES="${NAV_ROUTES:-/login,/knowledge,/chat,/agent,/agents,/doc-gen,/next-chats,/datasets,/files,/user-setting/profile}"

cd "${REPO_ROOT}"
mkdir -p "${RESULT_DIR}"

if command -v uv >/dev/null 2>&1; then
  PYTHON_CMD=(uv run python)
elif [[ -x "${REPO_ROOT}/uv" ]]; then
  PYTHON_CMD=("${REPO_ROOT}/uv" run python)
else
  PYTHON_CMD=(python)
fi

echo "Preparing 150 role test accounts..."
"${PYTHON_CMD[@]}" tools/prepare_role_test_accounts.py \
  --prefix "${PREFIX}" \
  --domain "${DOMAIN}" \
  --password "${PASSWORD}" \
  --managers "${MANAGERS}" \
  --users "${USERS}" \
  --output "${ACCOUNTS_FILE}"

echo "Waiting for RAGFlow API to become ready..."
deadline=$((SECONDS + WAIT_SECONDS))
while true; do
  http_code="$(curl --noproxy '*' -sS -o /dev/null -w '%{http_code}' --max-time 5 "${BASE_URL%/}/v1/system/version" || true)"
  if [[ "${http_code}" == "200" ]]; then
    break
  fi
  if (( SECONDS >= deadline )); then
    echo "RAGFlow API is not ready after ${WAIT_SECONDS}s, last HTTP code: ${http_code}" >&2
    exit 1
  fi
  sleep 5
done
echo "RAGFlow API is ready."

START_EPOCH="$(date +%s)"

(
  while true; do
    date '+===== %F %T ====='
    docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.BlockIO}}' || true
    sleep 5
  done
) >"${DOCKER_STATS_FILE}" 2>&1 &
STATS_PID="$!"
cleanup() {
  kill "${STATS_PID}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

run_case() {
  local name="$1"
  shift
  echo
  echo "===== ${name} ====="
  "${PYTHON_CMD[@]}" tools/concurrency_load_test.py \
    --base-url "${BASE_URL}" \
    --accounts-file "${ACCOUNTS_FILE}" \
    --json-output "${RESULT_DIR}/${name}.json" \
    --guard-probes \
    --guard-interval "${GUARD_INTERVAL}" \
    --guard-timeout "${GUARD_TIMEOUT}" \
    --guard-main-ports "${GUARD_MAIN_PORTS}" \
    --guard-heavy-ports "${GUARD_HEAVY_PORTS}" \
    --fail-on-guard-error \
    "$@"
}

run_case login_150c \
  --scenarios login \
  --total "${LOGIN_TOTAL}" \
  --concurrency "${LOGIN_CONCURRENCY}" \
  --timeout 420

run_case qa_100c \
  --scenarios qa \
  --qa-question "${QA_QUESTION}" \
  --total "${QA_TOTAL}" \
  --concurrency "${QA_CONCURRENCY}" \
  --timeout 900

run_case docgen_100c_submit \
  --scenarios docgen \
  --doc-type "${DOC_TYPE}" \
  --doc-topic "${DOC_TOPIC}" \
  --total "${DOCGEN_TOTAL}" \
  --concurrency "${DOCGEN_CONCURRENCY}" \
  --timeout 900

run_case agent_workflow_100c \
  --scenarios agent_workflow \
  --agent-workflow-run \
  --agent-workflow-input "${AGENT_WORKFLOW_INPUT}" \
  --total "${AGENT_WORKFLOW_TOTAL}" \
  --concurrency "${AGENT_WORKFLOW_CONCURRENCY}" \
  --timeout 600

run_case page_nav_150c \
  --scenarios page_nav \
  --total "${PAGE_NAV_TOTAL}" \
  --concurrency "${PAGE_NAV_CONCURRENCY}" \
  --timeout 420 \
  --nav-routes "${NAV_ROUTES}"

run_case combined_login_qa_docgen_agent_nav_150c \
  --scenarios login,qa,docgen,agent_workflow,page_nav \
  --mix login=1,qa=1,docgen=1,agent_workflow=1,page_nav=1 \
  --qa-question "${QA_QUESTION}" \
  --doc-type "${DOC_TYPE}" \
  --doc-topic "${DOC_TOPIC}" \
  --agent-workflow-run \
  --agent-workflow-input "${AGENT_WORKFLOW_INPUT}" \
  --total "${COMBINED_TOTAL}" \
  --concurrency "${COMBINED_CONCURRENCY}" \
  --timeout 900 \
  --nav-routes "${NAV_ROUTES}" \
  --guard-extra-seconds "${GUARD_EXTRA_SECONDS}"

cleanup
trap - EXIT

docker compose -f docker/docker-compose.yml ps >"${RESULT_DIR}/docker-compose-ps.txt" 2>&1 || true
docker logs --since "${START_EPOCH}" docker-rag-gpu-1 >"${DOCKER_LOG_FILE}" 2>&1 || true
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}' >"${RESULT_DIR}/docker-current-stats.txt" 2>&1 || true
"${PYTHON_CMD[@]}" - "${BASE_URL}" "${ACCOUNTS_FILE}" >"${RESULT_DIR}/docgen-queue-current.txt" 2>&1 <<'PY' || true
import csv
import sys
import time

import requests

from api.utils.crypt import crypt

base_url = sys.argv[1].rstrip("/")
accounts_file = sys.argv[2]
with open(accounts_file, newline="", encoding="utf-8") as fh:
    row = next(csv.DictReader(fh))

started = time.time()
login = requests.post(
    f"{base_url}/v1/user/login",
    json={"email": row["email"], "password": crypt(row["password"])},
    timeout=30,
)
token = login.headers.get("Authorization") or (login.json().get("data") or {}).get("access_token", "")
headers = {"Authorization": token} if token else {}
resp = requests.get(f"{base_url}/v1/doc_gen/queue", headers=headers, timeout=30)
print(resp.text)
print(f"HTTP {resp.status_code} time={time.time() - started:.6f}")
PY

"${PYTHON_CMD[@]}" tools/generate_concurrency_report.py \
  --result-dir "${RESULT_DIR}" \
  --accounts-file "${ACCOUNTS_FILE}" \
  --docker-log "${DOCKER_LOG_FILE}" \
  --output "${REPORT_FILE}" \
  --title "RAGFlow 150人登录/100问答/100文档生成/100智能体工作流/页面跳转并发测试报告"

echo
echo "All done."
echo "Result dir: ${RESULT_DIR}"
echo "Report: ${REPORT_FILE}"
