#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

BASE_URL="${BASE_URL:-http://127.0.0.1}"
PASSWORD="${PASSWORD:-123456}"
PREFIX="${PREFIX:-loadtest-150}"
DOMAIN="${DOMAIN:-example.test}"
MANAGERS="${MANAGERS:-75}"
USERS="${USERS:-75}"
ACCOUNTS_FILE="${ACCOUNTS_FILE:-/tmp/ragflow-150-accounts.csv}"
RESULT_DIR="${RESULT_DIR:-/tmp/ragflow-150-load-results}"
REPORT_FILE="${REPORT_FILE:-${RESULT_DIR}/ragflow_150_concurrency_report.md}"
DOCKER_LOG_FILE="${DOCKER_LOG_FILE:-${RESULT_DIR}/docker-rag-gpu.log}"
WAIT_SECONDS="${WAIT_SECONDS:-300}"

LOGIN_TOTAL="${LOGIN_TOTAL:-150}"
LOGIN_CONCURRENCY="${LOGIN_CONCURRENCY:-150}"
QA_TOTAL="${QA_TOTAL:-100}"
QA_CONCURRENCY="${QA_CONCURRENCY:-100}"
DOCGEN_TOTAL="${DOCGEN_TOTAL:-100}"
DOCGEN_CONCURRENCY="${DOCGEN_CONCURRENCY:-100}"
PAGE_NAV_TOTAL="${PAGE_NAV_TOTAL:-150}"
PAGE_NAV_CONCURRENCY="${PAGE_NAV_CONCURRENCY:-150}"
COMBINED_TOTAL="${COMBINED_TOTAL:-300}"
COMBINED_CONCURRENCY="${COMBINED_CONCURRENCY:-150}"

DOC_TYPE="${DOC_TYPE:-a1}"
DOC_TOPIC="${DOC_TOPIC:-150 user concurrent document generation load test}"
QA_QUESTION="${QA_QUESTION:-请用一句话回答：这是一次 RAGFlow 150 人并发压测中的问答请求吗？}"
NAV_ROUTES="${NAV_ROUTES:-/login,/knowledge,/chat,/file,/doc-gen,/next-chats,/datasets,/files,/user-setting/profile}"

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

run_case() {
  local name="$1"
  shift
  echo
  echo "===== ${name} ====="
  "${PYTHON_CMD[@]}" tools/concurrency_load_test.py \
    --base-url "${BASE_URL}" \
    --accounts-file "${ACCOUNTS_FILE}" \
    --json-output "${RESULT_DIR}/${name}.json" \
    "$@"
}

run_case login_150 \
  --scenarios login \
  --total "${LOGIN_TOTAL}" \
  --concurrency "${LOGIN_CONCURRENCY}" \
  --timeout 420

run_case qa_100_concurrent \
  --scenarios qa \
  --qa-question "${QA_QUESTION}" \
  --total "${QA_TOTAL}" \
  --concurrency "${QA_CONCURRENCY}" \
  --timeout 900

run_case docgen_100_concurrent \
  --scenarios docgen \
  --doc-type "${DOC_TYPE}" \
  --doc-topic "${DOC_TOPIC}" \
  --total "${DOCGEN_TOTAL}" \
  --concurrency "${DOCGEN_CONCURRENCY}" \
  --timeout 900

run_case page_nav_150 \
  --scenarios page_nav \
  --total "${PAGE_NAV_TOTAL}" \
  --concurrency "${PAGE_NAV_CONCURRENCY}" \
  --timeout 420 \
  --nav-routes "${NAV_ROUTES}"

run_case combined_api_page_150 \
  --scenarios login,qa,docgen,page_nav \
  --mix login=1,qa=1,docgen=1,page_nav=1 \
  --qa-question "${QA_QUESTION}" \
  --doc-type "${DOC_TYPE}" \
  --doc-topic "${DOC_TOPIC}" \
  --total "${COMBINED_TOTAL}" \
  --concurrency "${COMBINED_CONCURRENCY}" \
  --timeout 900 \
  --nav-routes "${NAV_ROUTES}"

echo
echo "Capturing Docker logs..."
docker logs --since "${START_EPOCH}" docker-rag-gpu-1 >"${DOCKER_LOG_FILE}" 2>&1 || true

"${PYTHON_CMD[@]}" tools/generate_concurrency_report.py \
  --result-dir "${RESULT_DIR}" \
  --accounts-file "${ACCOUNTS_FILE}" \
  --docker-log "${DOCKER_LOG_FILE}" \
  --output "${REPORT_FILE}" \
  --title "RAGFlow 150人登录/100问答/100文档生成/页面跳转并发测试报告"

echo
echo "All done."
echo "Accounts file: ${ACCOUNTS_FILE}"
echo "Result dir: ${RESULT_DIR}"
echo "Report: ${REPORT_FILE}"
