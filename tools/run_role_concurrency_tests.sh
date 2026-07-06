#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

BASE_URL="${BASE_URL:-http://127.0.0.1}"
PASSWORD="${PASSWORD:-123456}"
PREFIX="${PREFIX:-loadtest}"
DOMAIN="${DOMAIN:-example.test}"
MANAGERS="${MANAGERS:-25}"
USERS="${USERS:-25}"
ACCOUNTS_FILE="${ACCOUNTS_FILE:-/tmp/ragflow-role-test-accounts.csv}"
RESULT_DIR="${RESULT_DIR:-/tmp/ragflow-role-load-results}"
WAIT_SECONDS="${WAIT_SECONDS:-300}"

LOGIN_TOTAL="${LOGIN_TOTAL:-50}"
LOGIN_CONCURRENCY="${LOGIN_CONCURRENCY:-50}"
QA_TOTAL="${QA_TOTAL:-50}"
QA_CONCURRENCY="${QA_CONCURRENCY:-10}"
DOCGEN_TOTAL="${DOCGEN_TOTAL:-50}"
DOCGEN_CONCURRENCY="${DOCGEN_CONCURRENCY:-5}"
MANAGER_PARSE_TOTAL="${MANAGER_PARSE_TOTAL:-25}"
MANAGER_PARSE_CONCURRENCY="${MANAGER_PARSE_CONCURRENCY:-5}"
MIX_TOTAL="${MIX_TOTAL:-50}"
MIX_CONCURRENCY="${MIX_CONCURRENCY:-10}"

DOC_TYPE="${DOC_TYPE:-a1}"
DOC_TOPIC="${DOC_TOPIC:-Role concurrent load test document}"
QA_QUESTION="${QA_QUESTION:-请用一句话回答：这是一次多角色并发问答压测。}"
RUN_DOCGEN_POLL="${RUN_DOCGEN_POLL:-0}"
RUN_PARSE_POLL="${RUN_PARSE_POLL:-0}"

cd "${REPO_ROOT}"
mkdir -p "${RESULT_DIR}"

if command -v uv >/dev/null 2>&1; then
  PYTHON_CMD=(uv run python)
elif [[ -x "${REPO_ROOT}/uv" ]]; then
  PYTHON_CMD=("${REPO_ROOT}/uv" run python)
else
  PYTHON_CMD=(python)
fi

echo "Preparing role test accounts..."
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

run_case login_50 \
  --scenarios login \
  --total "${LOGIN_TOTAL}" \
  --concurrency "${LOGIN_CONCURRENCY}"

run_case qa_50 \
  --scenarios qa \
  --qa-question "${QA_QUESTION}" \
  --total "${QA_TOTAL}" \
  --concurrency "${QA_CONCURRENCY}"

DOCGEN_ARGS=(
  --scenarios docgen
  --doc-type "${DOC_TYPE}"
  --doc-topic "${DOC_TOPIC}"
  --total "${DOCGEN_TOTAL}"
  --concurrency "${DOCGEN_CONCURRENCY}"
)
if [[ "${RUN_DOCGEN_POLL}" == "1" ]]; then
  DOCGEN_ARGS+=(--docgen-poll)
fi
run_case docgen_50 "${DOCGEN_ARGS[@]}"

PARSE_ARGS=(
  --scenarios manager_parse
  --total "${MANAGER_PARSE_TOTAL}"
  --concurrency "${MANAGER_PARSE_CONCURRENCY}"
)
if [[ "${RUN_PARSE_POLL}" == "1" ]]; then
  PARSE_ARGS+=(--parse-poll)
fi
run_case manager_parse "${PARSE_ARGS[@]}"

run_case mixed_50 \
  --scenarios login,qa,docgen,manager_parse \
  --mix login=3,qa=4,docgen=2,manager_parse=1 \
  --doc-type "${DOC_TYPE}" \
  --doc-topic "${DOC_TOPIC}" \
  --qa-question "${QA_QUESTION}" \
  --total "${MIX_TOTAL}" \
  --concurrency "${MIX_CONCURRENCY}"

echo
echo "All done. Accounts file: ${ACCOUNTS_FILE}"
echo "JSON result files are in ${RESULT_DIR}"
