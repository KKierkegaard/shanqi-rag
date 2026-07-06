#!/usr/bin/env bash

set -euo pipefail

function usage() {
    echo "Usage: $0 [--disable-webserver] [--disable-taskexecutor] [--disable-datasync] [--consumer-no-beg=<num>] [--consumer-no-end=<num>] [--workers=<num>] [--host-id=<string>]"
    exit 1
}

ENABLE_WEBSERVER=1
ENABLE_TASKEXECUTOR=1
ENABLE_DATASYNC=1
ENABLE_MCP_SERVER=0
ENABLE_ADMIN_SERVER=0
INIT_SUPERUSER_ARGS=""
CONSUMER_NO_BEG=0
CONSUMER_NO_END=0
WORKERS=2

MCP_HOST="127.0.0.1"
MCP_PORT=9382
MCP_BASE_URL="http://127.0.0.1:9380"
MCP_SCRIPT_PATH="/ragflow/mcp/server/server.py"
MCP_MODE="self-host"
MCP_HOST_API_KEY=""
MCP_TRANSPORT_SSE_FLAG="--transport-sse-enabled"
MCP_TRANSPORT_STREAMABLE_HTTP_FLAG="--transport-streamable-http-enabled"
MCP_JSON_RESPONSE_FLAG="--json-response"

CURRENT_HOSTNAME="$(hostname)"
if [ ${#CURRENT_HOSTNAME} -le 32 ]; then
  DEFAULT_HOST_ID="$CURRENT_HOSTNAME"
else
  DEFAULT_HOST_ID="$(echo -n "$CURRENT_HOSTNAME" | md5sum | cut -d ' ' -f 1)"
fi
HOST_ID="$DEFAULT_HOST_ID"

for arg in "$@"; do
  case $arg in
    --disable-webserver)
      ENABLE_WEBSERVER=0
      shift
      ;;
    --disable-taskexecutor)
      ENABLE_TASKEXECUTOR=0
      shift
      ;;
    --disable-datasync)
      ENABLE_DATASYNC=0
      shift
      ;;
    --enable-mcpserver)
      ENABLE_MCP_SERVER=1
      shift
      ;;
    --enable-adminserver)
      ENABLE_ADMIN_SERVER=1
      shift
      ;;
    --init-superuser)
      INIT_SUPERUSER_ARGS="--init-superuser"
      shift
      ;;
    --mcp-host=*)
      MCP_HOST="${arg#*=}"
      shift
      ;;
    --mcp-port=*)
      MCP_PORT="${arg#*=}"
      shift
      ;;
    --mcp-base-url=*)
      MCP_BASE_URL="${arg#*=}"
      shift
      ;;
    --mcp-mode=*)
      MCP_MODE="${arg#*=}"
      shift
      ;;
    --mcp-host-api-key=*)
      MCP_HOST_API_KEY="${arg#*=}"
      shift
      ;;
    --mcp-script-path=*)
      MCP_SCRIPT_PATH="${arg#*=}"
      shift
      ;;
    --no-transport-sse-enabled)
      MCP_TRANSPORT_SSE_FLAG="--no-transport-sse-enabled"
      shift
      ;;
    --no-transport-streamable-http-enabled)
      MCP_TRANSPORT_STREAMABLE_HTTP_FLAG="--no-transport-streamable-http-enabled"
      shift
      ;;
    --no-json-response)
      MCP_JSON_RESPONSE_FLAG="--no-json-response"
      shift
      ;;
    --consumer-no-beg=*)
      CONSUMER_NO_BEG="${arg#*=}"
      shift
      ;;
    --consumer-no-end=*)
      CONSUMER_NO_END="${arg#*=}"
      shift
      ;;
    --workers=*)
      WORKERS="${arg#*=}"
      shift
      ;;
    --host-id=*)
      HOST_ID="${arg#*=}"
      shift
      ;;
    *)
      usage
      ;;
  esac
done

CONF_DIR="/ragflow/conf"
TEMPLATE_FILE="${CONF_DIR}/service_conf.yaml.template"
CONF_FILE="${CONF_DIR}/service_conf.yaml"
rm -f "${CONF_FILE}"
while IFS= read -r line || [[ -n "$line" ]]; do
    eval "echo \"$line\"" >> "${CONF_FILE}"
done < "${TEMPLATE_FILE}"

export LD_LIBRARY_PATH="/usr/lib/x86_64-linux-gnu/"
export PYTHONPATH=/ragflow/
PY=python3
WATCHER="${PY} /ragflow/docker/dev/restart_on_change.py"
WEB_PORT="${RAGFLOW_WEB_DEV_PORT:-8000}"

function ensure_docling() {
    [[ "${USE_DOCLING:-false}" == "true" ]] || return 0
    python3 -c 'import pip' >/dev/null 2>&1 || python3 -m ensurepip --upgrade || true
    DOCLING_PIN="${DOCLING_VERSION:-==2.58.0}"
    python3 -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('docling') else 1)" \
      || python3 -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple --extra-index-url https://pypi.org/simple --no-cache-dir "docling${DOCLING_PIN}"
}

function ensure_mineru() {
    [[ "${USE_MINERU:-false}" == "true" ]] || return 0

    export HUGGINGFACE_HUB_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

    local default_prefix="/ragflow/uv_tools"
    local venv_dir="${default_prefix}/.venv"
    local exe="${MINERU_EXECUTABLE:-${venv_dir}/bin/mineru}"

    if [[ -x "${exe}" ]]; then
      export MINERU_EXECUTABLE="${exe}"
      return 0
    fi

    (
        set -e
        mkdir -p "${default_prefix}"
        cd "${default_prefix}"
        [[ -d "${venv_dir}" ]] || uv venv "${venv_dir}"

        source "${venv_dir}/bin/activate"
        uv pip install -U "mineru[core]" -i https://mirrors.aliyun.com/pypi/simple --extra-index-url https://pypi.org/simple
        deactivate
    )
    export MINERU_EXECUTABLE="${exe}"
}

function start_mcp_server() {
    ${WATCHER} \
        --watch /ragflow/mcp \
        --watch /ragflow/common \
        --watch /ragflow/plugin \
        -- "${PY}" "${MCP_SCRIPT_PATH}" \
        --host="${MCP_HOST}" \
        --port="${MCP_PORT}" \
        --base-url="${MCP_BASE_URL}" \
        --mode="${MCP_MODE}" \
        --api-key="${MCP_HOST_API_KEY}" \
        "${MCP_TRANSPORT_SSE_FLAG}" \
        "${MCP_TRANSPORT_STREAMABLE_HTTP_FLAG}" \
        "${MCP_JSON_RESPONSE_FLAG}" &
}

function start_frontend_dev() {
    cd /ragflow/web
    if [ ! -d node_modules ] || [ -z "$(ls -A node_modules 2>/dev/null)" ]; then
        npm install
    fi
    npm run dev -- --host 0.0.0.0 --port "${WEB_PORT}" &
}

function start_backend_dev() {
    ${WATCHER} \
        --watch /ragflow/api \
        --watch /ragflow/rag \
        --watch /ragflow/common \
        --watch /ragflow/deepdoc \
        --watch /ragflow/agent \
        --watch /ragflow/graphrag \
        --watch /ragflow/agentic_reasoning \
        --watch /ragflow/plugin \
        --watch /ragflow/mcp \
        --watch /ragflow/doc_gen_new \
        --watch /ragflow/third_party \
        --watch /ragflow/etomd.py \
        --watch /ragflow/conf/service_conf.yaml.template \
        -- "${PY}" /ragflow/api/ragflow_server.py --debug ${INIT_SUPERUSER_ARGS} &
}

function start_admin_dev() {
    ${WATCHER} \
        --watch /ragflow/admin \
        --watch /ragflow/api \
        --watch /ragflow/common \
        --watch /ragflow/rag \
        --watch /ragflow/plugin \
        --watch /ragflow/conf/service_conf.yaml.template \
        -- "${PY}" /ragflow/admin/server/admin_server.py &
}

function task_exe_dev() {
    local consumer_id="$1"
    local host_id="$2"

    ${WATCHER} \
        --watch /ragflow/rag \
        --watch /ragflow/api \
        --watch /ragflow/common \
        --watch /ragflow/deepdoc \
        --watch /ragflow/agent \
        --watch /ragflow/graphrag \
        --watch /ragflow/plugin \
        --watch /ragflow/doc_gen_new \
        --watch /ragflow/third_party \
        -- "${PY}" /ragflow/rag/svr/task_executor.py "${host_id}_${consumer_id}" &
}

function start_datasync_dev() {
    ${WATCHER} \
        --watch /ragflow/rag \
        --watch /ragflow/api \
        --watch /ragflow/common \
        --watch /ragflow/plugin \
        -- "${PY}" /ragflow/rag/svr/sync_data_source.py &
}

ensure_docling
ensure_mineru

if [[ "${ENABLE_WEBSERVER}" -eq 1 ]]; then
    echo "Starting nginx..."
    /usr/sbin/nginx

    echo "Starting frontend dev server on ${WEB_PORT}..."
    start_frontend_dev

    echo "Starting ragflow_server in dev mode..."
    start_backend_dev
fi

if [[ "${ENABLE_DATASYNC}" -eq 1 ]]; then
    echo "Starting data sync in dev mode..."
    start_datasync_dev
fi

if [[ "${ENABLE_ADMIN_SERVER}" -eq 1 ]]; then
    echo "Starting admin_server in dev mode..."
    start_admin_dev
fi

if [[ "${ENABLE_MCP_SERVER}" -eq 1 ]]; then
    start_mcp_server
fi

if [[ "${ENABLE_TASKEXECUTOR}" -eq 1 ]]; then
    if [[ "${CONSUMER_NO_END}" -gt "${CONSUMER_NO_BEG}" ]]; then
        for (( i=CONSUMER_NO_BEG; i<CONSUMER_NO_END; i++ ))
        do
          task_exe_dev "${i}" "${HOST_ID}"
        done
    else
        for (( i=0; i<WORKERS; i++ ))
        do
          task_exe_dev "${i}" "${HOST_ID}"
        done
    fi
fi

wait
