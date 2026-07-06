#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DOCKER_DIR="${REPO_ROOT}/docker"

BASE_URL="${BASE_URL:-http://127.0.0.1}"
USER_PASSWORD="${USER_PASSWORD:-123456}"
ACCOUNT_LIMIT="${ACCOUNT_LIMIT:-50}"
ACCOUNTS_FILE="${ACCOUNTS_FILE:-/tmp/ragflow_accounts_${USER}_$$.csv}"
KEEP_ACCOUNTS="${KEEP_ACCOUNTS:-0}"

LOGIN_TOTAL="${LOGIN_TOTAL:-30}"
LOGIN_CONCURRENCY="${LOGIN_CONCURRENCY:-10}"
QA_TOTAL="${QA_TOTAL:-6}"
QA_CONCURRENCY="${QA_CONCURRENCY:-2}"
DOCGEN_TOTAL="${DOCGEN_TOTAL:-3}"
DOCGEN_CONCURRENCY="${DOCGEN_CONCURRENCY:-1}"
MIX_TOTAL="${MIX_TOTAL:-12}"
MIX_CONCURRENCY="${MIX_CONCURRENCY:-3}"
DOC_TYPE="${DOC_TYPE:-a1}"
DOC_TOPIC="${DOC_TOPIC:-Docker concurrent load test document}"
QA_QUESTION="${QA_QUESTION:-请用一句话回答：这是一次并发问答压测。}"
RESULT_DIR="${RESULT_DIR:-/tmp/ragflow-load-results}"
RUN_DOCGEN_POLL="${RUN_DOCGEN_POLL:-0}"
WAIT_SECONDS="${WAIT_SECONDS:-300}"

cleanup() {
  if [[ "${KEEP_ACCOUNTS}" != "1" ]]; then
    rm -f "${ACCOUNTS_FILE}"
  fi
}
trap cleanup EXIT

cd "${REPO_ROOT}"
mkdir -p "${RESULT_DIR}"

if [[ -f "${DOCKER_DIR}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${DOCKER_DIR}/.env"
  set +a
fi

MYSQL_USER="${MYSQL_USER:-root}"
MYSQL_PASSWORD="${MYSQL_PASSWORD:-infini_rag_flow}"
MYSQL_DBNAME="${MYSQL_DBNAME:-rag_flow}"

if command -v uv >/dev/null 2>&1; then
  PYTHON_CMD=(uv run python)
elif [[ -x "${REPO_ROOT}/uv" ]]; then
  PYTHON_CMD=("${REPO_ROOT}/uv" run python)
else
  PYTHON_CMD=(python)
fi

echo "Exporting active users from MySQL container..."
{
  printf 'email,password\n'
  docker compose -f "${DOCKER_DIR}/docker-compose.yml" exec -T mysql \
    mysql -u"${MYSQL_USER}" -p"${MYSQL_PASSWORD}" "${MYSQL_DBNAME}" -N -B \
      -e "SELECT email, '${USER_PASSWORD}' FROM user WHERE status='1' AND is_active='1' AND email <> '' ORDER BY create_date DESC LIMIT ${ACCOUNT_LIMIT};" \
    | tr '\t' ','
} > "${ACCOUNTS_FILE}"

ACCOUNT_COUNT=$(( $(wc -l < "${ACCOUNTS_FILE}") - 1 ))
if (( ACCOUNT_COUNT <= 0 )); then
  echo "No active users found in database." >&2
  exit 1
fi

echo "Using ${ACCOUNT_COUNT} account(s) from ${ACCOUNTS_FILE}"
echo "Base URL: ${BASE_URL}"

echo "Waiting for RAGFlow API to become ready..."
deadline=$((SECONDS + WAIT_SECONDS))
while true; do
  http_code="$(curl --noproxy '*' -sS -o /dev/null -w '%{http_code}' --max-time 5 "${BASE_URL%/}/v1/system/version" || true)"
  if [[ "${http_code}" == "200" ]]; then
    break
  fi
  if (( SECONDS >= deadline )); then
    echo "RAGFlow API is not ready after ${WAIT_SECONDS}s, last HTTP code: ${http_code}" >&2
    echo "Check: docker compose -f ${DOCKER_DIR}/docker-compose.yml logs --tail=200 rag-gpu" >&2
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

run_case login \
  --scenarios login \
  --total "${LOGIN_TOTAL}" \
  --concurrency "${LOGIN_CONCURRENCY}"

run_case qa \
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
run_case docgen "${DOCGEN_ARGS[@]}"

run_case mixed \
  --scenarios login,qa,docgen \
  --mix login=3,qa=6,docgen=1 \
  --doc-type "${DOC_TYPE}" \
  --doc-topic "${DOC_TOPIC}" \
  --qa-question "${QA_QUESTION}" \
  --total "${MIX_TOTAL}" \
  --concurrency "${MIX_CONCURRENCY}"

echo
echo "All done. JSON result files are in ${RESULT_DIR}"
