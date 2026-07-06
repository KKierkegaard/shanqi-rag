#!/usr/bin/env bash

set -e

# -----------------------------------------------------------------------------
# Usage and command-line argument parsing
# -----------------------------------------------------------------------------
function usage() {
    echo "Usage: $0 [--disable-webserver] [--disable-taskexecutor] [--disable-datasync] [--consumer-no-beg=<num>] [--consumer-no-end=<num>] [--workers=<num>] [--host-id=<string>]"
    echo
    echo "  --disable-webserver             Disables the web server (nginx + ragflow_server)."
    echo "  --disable-taskexecutor          Disables task executor workers."
    echo "  --disable-datasync              Disables synchronization of datasource workers."
    echo "  --enable-mcpserver              Enables the MCP server."
    echo "  --enable-adminserver            Enables the Admin server."
    echo "  --init-superuser                Initializes the superuser."
    echo "  --consumer-no-beg=<num>         Start range for consumers (if using range-based)."
    echo "  --consumer-no-end=<num>         End range for consumers (if using range-based)."
    echo "  --workers=<num>                 Number of task executors to run (if range is not used)."
    echo "  --host-id=<string>              Unique ID for the host (defaults to \`hostname\`)."
    echo
    echo "Examples:"
    echo "  $0 --disable-taskexecutor"
    echo "  $0 --disable-webserver --consumer-no-beg=0 --consumer-no-end=5"
    echo "  $0 --disable-webserver --workers=2 --host-id=myhost123"
    echo "  $0 --enable-mcpserver"
    echo "  $0 --enable-adminserver"
    echo "  $0 --init-superuser"
    exit 1
}

ENABLE_WEBSERVER=1 # Default to enable web server
ENABLE_TASKEXECUTOR=1  # Default to enable task executor
ENABLE_DATASYNC=1
ENABLE_MCP_SERVER=0
ENABLE_ADMIN_SERVER=0 # Default close admin server
INIT_SUPERUSER_ARGS="" # Default to not initialize superuser
CONSUMER_NO_BEG=0
CONSUMER_NO_END=0
WORKERS="${RAGFLOW_TASK_EXECUTOR_COUNT:-1}"

MCP_HOST="127.0.0.1"
MCP_PORT=9382
MCP_BASE_URL="http://127.0.0.1:9380"
MCP_SCRIPT_PATH="/ragflow/mcp/server/server.py"
MCP_MODE="self-host"
MCP_HOST_API_KEY=""
MCP_TRANSPORT_SSE_FLAG="--transport-sse-enabled"
MCP_TRANSPORT_STREAMABLE_HTTP_FLAG="--transport-streamable-http-enabled"
MCP_JSON_RESPONSE_FLAG="--json-response"

# -----------------------------------------------------------------------------
# Host ID logic:
#   1. By default, use the system hostname if length <= 32
#   2. Otherwise, use the full MD5 hash of the hostname (32 hex chars)
# -----------------------------------------------------------------------------
CURRENT_HOSTNAME="$(hostname)"
if [ ${#CURRENT_HOSTNAME} -le 32 ]; then
  DEFAULT_HOST_ID="$CURRENT_HOSTNAME"
else
  DEFAULT_HOST_ID="$(echo -n "$CURRENT_HOSTNAME" | md5sum | cut -d ' ' -f 1)"
fi

HOST_ID="$DEFAULT_HOST_ID"

# Parse arguments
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

# -----------------------------------------------------------------------------
# Replace env variables in the service_conf.yaml file
# -----------------------------------------------------------------------------
CONF_DIR="/ragflow/conf"
TEMPLATE_FILE="${CONF_DIR}/service_conf.yaml.template"
CONF_FILE="${CONF_DIR}/service_conf.yaml"

rm -f "${CONF_FILE}"
while IFS= read -r line || [[ -n "$line" ]]; do
    eval "echo \"$line\"" >> "${CONF_FILE}"
done < "${TEMPLATE_FILE}"

export LD_LIBRARY_PATH="/usr/lib/x86_64-linux-gnu/"
PY=python3

# -----------------------------------------------------------------------------
# Function(s)
# -----------------------------------------------------------------------------

function task_exe() {
    local consumer_id="$1"
    local host_id="$2"

    JEMALLOC_PATH="$(pkg-config --variable=libdir jemalloc)/libjemalloc.so"
    while true; do
        LD_PRELOAD="$JEMALLOC_PATH" \
        "$PY" rag/svr/task_executor.py "${host_id}_${consumer_id}"  &
        wait;
        sleep 1;
    done
}

function start_mcp_server() {
    echo "Starting MCP Server on ${MCP_HOST}:${MCP_PORT} with base URL ${MCP_BASE_URL}..."
    "$PY" "${MCP_SCRIPT_PATH}" \
        --host="${MCP_HOST}" \
        --port="${MCP_PORT}" \
        --base-url="${MCP_BASE_URL}" \
        --mode="${MCP_MODE}" \
        --api-key="${MCP_HOST_API_KEY}" \
        "${MCP_TRANSPORT_SSE_FLAG}" \
        "${MCP_TRANSPORT_STREAMABLE_HTTP_FLAG}" \
        "${MCP_JSON_RESPONSE_FLAG}" &
}

function start_ragflow_api_server() {
    local port="$1"
    local label="$2"
    local nice_level="${3:-0}"
    local ionice_class="${4:-2}"
    local ionice_level="${5:-4}"
    local update_progress_enabled="${6:-true}"

    echo "Starting ${label} on ${RAGFLOW_HOST:-0.0.0.0}:${port} with nice=${nice_level}, ionice=${ionice_class}:${ionice_level}..."
    while true; do
        if command -v ionice >/dev/null 2>&1; then
            RAGFLOW_HTTP_PORT="${port}" RAGFLOW_ENABLE_UPDATE_PROGRESS_THREAD="${update_progress_enabled}" ionice -c "${ionice_class}" -n "${ionice_level}" nice -n "${nice_level}" "$PY" api/ragflow_server.py ${INIT_SUPERUSER_ARGS} &
        else
            RAGFLOW_HTTP_PORT="${port}" RAGFLOW_ENABLE_UPDATE_PROGRESS_THREAD="${update_progress_enabled}" nice -n "${nice_level}" "$PY" api/ragflow_server.py ${INIT_SUPERUSER_ARGS} &
        fi
        local child_pid=$!
        local exit_code=0
        set +e
        wait "${child_pid}"
        exit_code=$?
        set -e
        echo "${label} process ${child_pid} exited with code ${exit_code}; restarting in 1s..." >&2
        sleep 1
    done &
}

function wait_for_http_ready() {
    local host="$1"
    local port="$2"
    local label="$3"
    local timeout="${4:-600}"
    local interval="${5:-2}"
    local path="${6:-/v1/system/ping}"
    local elapsed=0

    echo "Waiting for ${label} HTTP readiness on ${host}:${port}${path} for up to ${timeout}s..."
    while [[ "${elapsed}" -lt "${timeout}" ]]; do
        if curl --noproxy '*' -fsS --max-time "${RAGFLOW_READY_PROBE_TIMEOUT_SECONDS:-5}" "http://${host}:${port}${path}" >/dev/null 2>&1; then
            echo "${label} is ready on ${host}:${port}."
            return 0
        fi
        sleep "${interval}"
        elapsed=$((elapsed + interval))
    done

    echo "Timed out waiting for ${label} HTTP readiness on ${host}:${port}; delaying background services to protect the web API." >&2
    return 1
}

function terminate_api_on_port() {
    local port="$1"
    local pids
    local grace="${RAGFLOW_WATCHDOG_KILL_GRACE_SECONDS:-5}"
    pids="$(ss -ltnp 2>/dev/null | awk -v port=":${port}" '$4 ~ port"$" && $0 ~ /python/ {print $NF}' | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | sort -u)"
    if [[ -n "${pids}" ]]; then
        echo "Terminating API listener(s) on port ${port}: ${pids}"
        echo "${pids}" | xargs -r kill -TERM
        sleep "${grace}"
        for pid in ${pids}; do
            if kill -0 "${pid}" >/dev/null 2>&1; then
                echo "API listener ${pid} on port ${port} did not stop after ${grace}s; sending SIGKILL." >&2
                kill -KILL "${pid}" >/dev/null 2>&1 || true
            fi
        done
        return 0
    fi
    echo "No python listener pid found for port ${port}; skip termination." >&2
}

function api_watchdog() {
    local port="$1"
    local label="$2"
    local path="${3:-/v1/system/ping}"
    local interval="${RAGFLOW_WATCHDOG_INTERVAL_SECONDS:-15}"
    local timeout="${RAGFLOW_WATCHDOG_PROBE_TIMEOUT_SECONDS:-15}"
    local max_failures="${RAGFLOW_WATCHDOG_FAILURES:-6}"
    local failures=0

    echo "Starting ${label} watchdog on 127.0.0.1:${port}${path}."
    while true; do
        if curl --noproxy '*' -fsS --max-time "${timeout}" "http://127.0.0.1:${port}${path}" >/dev/null 2>&1; then
            failures=0
        else
            failures=$((failures + 1))
            echo "${label} watchdog failure ${failures}/${max_failures} on port ${port}." >&2
            if [[ "${failures}" -ge "${max_failures}" ]]; then
                echo "${label} is unhealthy; terminating port ${port} process for supervisor restart." >&2
                terminate_api_on_port "${port}"
                sleep "${RAGFLOW_WATCHDOG_RESTART_GRACE_SECONDS:-5}"
                failures=0
            fi
        fi
        sleep "${interval}"
    done &
}

function startup_delay() {
    local seconds="${1:-0}"
    local label="$2"
    if [[ "${seconds}" -gt 0 ]]; then
        echo "Delaying ${label} for ${seconds}s..."
        sleep "${seconds}"
    fi
}

function total_memory_mb() {
    awk '/MemTotal/ {printf "%d", $2 / 1024}' /proc/meminfo 2>/dev/null || echo 0
}

function render_nginx_upstreams() {
    local main_ports_csv="$1"
    local auth_ports_csv="$2"
    local heavy_port="$3"
    local upstream_file="/etc/nginx/conf.d/ragflow_upstreams.conf"

    {
        echo "upstream ragflow_auth_api {"
        echo "    least_conn;"
        IFS=',' read -ra auth_ports <<< "${auth_ports_csv}"
        for port in "${auth_ports[@]}"; do
            [[ -n "${port}" ]] || continue
            echo "    server 127.0.0.1:${port} max_fails=0;"
        done
        echo "    keepalive 64;"
        echo "}"
        echo
        echo "upstream ragflow_main_api {"
        echo "    least_conn;"
        IFS=',' read -ra main_ports <<< "${main_ports_csv}"
        for port in "${main_ports[@]}"; do
            [[ -n "${port}" ]] || continue
            echo "    server 127.0.0.1:${port} max_fails=0;"
        done
        echo "    keepalive 64;"
        echo "}"
        echo
        echo "upstream ragflow_light_api {"
        echo "    least_conn;"
        IFS=',' read -ra auth_ports <<< "${auth_ports_csv}"
        for port in "${auth_ports[@]}"; do
            [[ -n "${port}" ]] || continue
            echo "    server 127.0.0.1:${port} max_fails=0;"
        done
        IFS=',' read -ra main_ports <<< "${main_ports_csv}"
        for port in "${main_ports[@]}"; do
            [[ -n "${port}" ]] || continue
            echo "    server 127.0.0.1:${port} max_fails=0;"
        done
        echo "    keepalive 128;"
        echo "}"
        echo
        echo "upstream ragflow_heavy_api {"
        echo "    server 127.0.0.1:${heavy_port} max_fails=0;"
        echo "    keepalive 32;"
        echo "}"
    } > "${upstream_file}"
    echo "Rendered nginx upstreams to ${upstream_file}: auth=${auth_ports_csv}, main=${main_ports_csv}, heavy=${heavy_port}"
}

function prepare_nginx_runtime_dirs() {
    mkdir -p /var/cache/nginx/ragflow_public
}

function warm_nginx_public_cache() {
    curl --noproxy '*' -fsS --max-time 5 "http://127.0.0.1/v1/user/login/channels" >/dev/null 2>&1 || true
}

function ensure_docling() {
    [[ "${USE_DOCLING}" == "true" ]] || { echo "[docling] disabled by USE_DOCLING"; return 0; }
    python3 -c 'import pip' >/dev/null 2>&1 || python3 -m ensurepip --upgrade || true
    DOCLING_PIN="${DOCLING_VERSION:-==2.58.0}"
    python3 -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('docling') else 1)" \
      || python3 -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple --extra-index-url https://pypi.org/simple --no-cache-dir "docling${DOCLING_PIN}"
}

function ensure_mineru() {
    [[ "${USE_MINERU}" == "true" ]] || { echo "[mineru] disabled by USE_MINERU"; return 0; }

    export HUGGINGFACE_HUB_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

    local default_prefix="/ragflow/uv_tools"
    local venv_dir="${default_prefix}/.venv"
    local exe="${MINERU_EXECUTABLE:-${venv_dir}/bin/mineru}"

    if [[ -x "${exe}" ]]; then
      echo "[mineru] found: ${exe}"
      export MINERU_EXECUTABLE="${exe}"
      return 0
    fi

    echo "[mineru] not found, bootstrapping with uv ..."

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
    if ! "${MINERU_EXECUTABLE}" --help >/dev/null 2>&1; then
      echo "[mineru] installation failed: ${MINERU_EXECUTABLE} not working" >&2
      return 1
    fi
    echo "[mineru] installed: ${MINERU_EXECUTABLE}"
}
# -----------------------------------------------------------------------------
# Start components based on flags
# -----------------------------------------------------------------------------
ensure_docling
ensure_mineru

if [[ "${ENABLE_WEBSERVER}" -eq 1 ]]; then
    MAIN_API_PORT="${RAGFLOW_MAIN_API_PORT:-${RAGFLOW_HTTP_PORT:-9380}}"
    DETECTED_MEMORY_MB="$(total_memory_mb)"
    if [[ -z "${RAGFLOW_AUTH_API_PORTS:-}" ]]; then
        AUTH_API_PORTS="9385,9386"
    else
        AUTH_API_PORTS="${RAGFLOW_AUTH_API_PORTS}"
    fi
    if [[ -z "${RAGFLOW_MAIN_API_PORTS:-}" ]]; then
        MAIN_API_PORTS="${MAIN_API_PORT},9384"
    else
        MAIN_API_PORTS="${RAGFLOW_MAIN_API_PORTS}"
    fi
    HEAVY_API_PORT="${RAGFLOW_HEAVY_API_PORT:-9383}"
    if [[ -z "${RAGFLOW_ENABLE_HEAVY_API:-}" ]]; then
        if [[ "${DETECTED_MEMORY_MB}" -gt 0 && "${DETECTED_MEMORY_MB}" -lt 4096 ]]; then
            ENABLE_HEAVY_API="false"
        else
            ENABLE_HEAVY_API="true"
        fi
    else
        ENABLE_HEAVY_API="${RAGFLOW_ENABLE_HEAVY_API}"
    fi
    AUTH_API_NICE="${RAGFLOW_AUTH_API_NICE:-0}"
    MAIN_API_NICE="${RAGFLOW_MAIN_API_NICE:-0}"
    HEAVY_API_NICE="${RAGFLOW_HEAVY_API_NICE:-10}"
    AUTH_API_IONICE_CLASS="${RAGFLOW_AUTH_API_IONICE_CLASS:-2}"
    AUTH_API_IONICE_LEVEL="${RAGFLOW_AUTH_API_IONICE_LEVEL:-2}"
    MAIN_API_IONICE_CLASS="${RAGFLOW_MAIN_API_IONICE_CLASS:-2}"
    MAIN_API_IONICE_LEVEL="${RAGFLOW_MAIN_API_IONICE_LEVEL:-4}"
    HEAVY_API_IONICE_CLASS="${RAGFLOW_HEAVY_API_IONICE_CLASS:-2}"
    HEAVY_API_IONICE_LEVEL="${RAGFLOW_HEAVY_API_IONICE_LEVEL:-7}"
    AUTH_API_WAIT_TIMEOUT="${RAGFLOW_AUTH_API_WAIT_TIMEOUT_SECONDS:-900}"
    MAIN_API_WAIT_TIMEOUT="${RAGFLOW_MAIN_API_WAIT_TIMEOUT_SECONDS:-900}"
    HEAVY_API_START_DELAY="${RAGFLOW_HEAVY_API_START_DELAY_SECONDS:-60}"
    BACKGROUND_START_DELAY="${RAGFLOW_BACKGROUND_START_DELAY_SECONDS:-15}"
    MAIN_API_START_DELAY="${RAGFLOW_MAIN_API_START_DELAY_SECONDS:-5}"

    echo "Detected memory: ${DETECTED_MEMORY_MB} MB; using auth ports=${AUTH_API_PORTS}, main ports=${MAIN_API_PORTS}, heavy port=${HEAVY_API_PORT}, heavy enabled=${ENABLE_HEAVY_API}."

    IFS=',' read -ra AUTH_API_PORT_ARRAY <<< "${AUTH_API_PORTS}"
    for port in "${AUTH_API_PORT_ARRAY[@]}"; do
        [[ -n "${port}" ]] || continue
        start_ragflow_api_server "${port}" "ragflow_server(auth-api:${port})" "${AUTH_API_NICE}" "${AUTH_API_IONICE_CLASS}" "${AUTH_API_IONICE_LEVEL}" "false"
    done

    auth_ready=0
    for port in "${AUTH_API_PORT_ARRAY[@]}"; do
        [[ -n "${port}" ]] || continue
        if wait_for_http_ready "127.0.0.1" "${port}" "ragflow_server(auth-api:${port})" "${AUTH_API_WAIT_TIMEOUT}"; then
            auth_ready=1
        fi
    done

    if [[ "${auth_ready}" -ne 1 ]]; then
        echo "No auth API instance is ready; keeping only the API supervisors running." >&2
        wait
    fi

    render_nginx_upstreams "${MAIN_API_PORTS}" "${AUTH_API_PORTS}" "${HEAVY_API_PORT}"
    prepare_nginx_runtime_dirs
    echo "Starting nginx after auth API is ready..."
    /usr/sbin/nginx
    warm_nginx_public_cache
    if [[ "${RAGFLOW_ENABLE_API_WATCHDOG:-false}" == "true" ]]; then
        for port in "${AUTH_API_PORT_ARRAY[@]}"; do
            [[ -n "${port}" ]] || continue
            api_watchdog "${port}" "ragflow_server(auth-api:${port})"
        done
    fi

    startup_delay "${MAIN_API_START_DELAY}" "ragflow_server(main-api)"
    IFS=',' read -ra MAIN_API_PORT_ARRAY <<< "${MAIN_API_PORTS}"
    for port in "${MAIN_API_PORT_ARRAY[@]}"; do
        [[ -n "${port}" ]] || continue
        start_ragflow_api_server "${port}" "ragflow_server(main-api:${port})" "${MAIN_API_NICE}" "${MAIN_API_IONICE_CLASS}" "${MAIN_API_IONICE_LEVEL}" "false"
    done

    main_ready=0
    for port in "${MAIN_API_PORT_ARRAY[@]}"; do
        [[ -n "${port}" ]] || continue
        if wait_for_http_ready "127.0.0.1" "${port}" "ragflow_server(main-api:${port})" "${MAIN_API_WAIT_TIMEOUT}"; then
            main_ready=1
        fi
    done

    if [[ "${main_ready}" -ne 1 ]]; then
        echo "No main API instance is ready; keeping only the main API supervisors running." >&2
        wait
    fi

    if [[ "${ENABLE_HEAVY_API}" == "true" && "${HEAVY_API_PORT}" != "${MAIN_API_PORT}" ]]; then
        startup_delay "${HEAVY_API_START_DELAY}" "ragflow_server(heavy-api)"
        start_ragflow_api_server "${HEAVY_API_PORT}" "ragflow_server(heavy-api)" "${HEAVY_API_NICE}" "${HEAVY_API_IONICE_CLASS}" "${HEAVY_API_IONICE_LEVEL}" "true"
        wait_for_http_ready "127.0.0.1" "${HEAVY_API_PORT}" "ragflow_server(heavy-api)" "${RAGFLOW_HEAVY_API_WAIT_TIMEOUT_SECONDS:-900}" || true
    fi

    if [[ "${RAGFLOW_ENABLE_API_WATCHDOG:-false}" == "true" ]]; then
        for port in "${MAIN_API_PORT_ARRAY[@]}"; do
            [[ -n "${port}" ]] || continue
            api_watchdog "${port}" "ragflow_server(main-api:${port})"
        done
    fi
    if [[ "${RAGFLOW_ENABLE_HEAVY_API_WATCHDOG:-false}" == "true" && "${ENABLE_HEAVY_API}" == "true" && "${HEAVY_API_PORT}" != "${MAIN_API_PORT}" ]]; then
        api_watchdog "${HEAVY_API_PORT}" "ragflow_server(heavy-api)"
    fi

    startup_delay "${BACKGROUND_START_DELAY}" "background services"
fi

if [[ "${ENABLE_DATASYNC}" -eq 1 ]]; then
    echo "Starting data sync..."
    while true; do
        "$PY" rag/svr/sync_data_source.py &
        wait;
        sleep 1;
    done &
fi

if [[ "${ENABLE_ADMIN_SERVER}" -eq 1 ]]; then
    echo "Starting admin_server..."
    while true; do
        "$PY" admin/server/admin_server.py &
        wait;
        sleep 1;
    done &
fi

if [[ "${ENABLE_MCP_SERVER}" -eq 1 ]]; then
    start_mcp_server
fi


if [[ "${ENABLE_TASKEXECUTOR}" -eq 1 ]]; then
    if [[ "${CONSUMER_NO_END}" -gt "${CONSUMER_NO_BEG}" ]]; then
        echo "Starting task executors on host '${HOST_ID}' for IDs in [${CONSUMER_NO_BEG}, ${CONSUMER_NO_END})..."
        for (( i=CONSUMER_NO_BEG; i<CONSUMER_NO_END; i++ ))
        do
          task_exe "${i}" "${HOST_ID}" &
        done
    else
        # Otherwise, start a fixed number of workers
        echo "Starting ${WORKERS} task executor(s) on host '${HOST_ID}'..."
        for (( i=0; i<WORKERS; i++ ))
        do
          task_exe "${i}" "${HOST_ID}" &
        done
    fi
fi

wait
