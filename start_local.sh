#!/bin/bash
# =====================================================================
# RagFlow 本地源码启动脚本（仅使用 Docker 第三方服务 + MinerU）
# 用法: bash start_local.sh
# =====================================================================

set -e

# -----------------------------------------------------------------------
# 1. 启动 Docker 中的第三方服务
# -----------------------------------------------------------------------
echo "[1/5] 启动 Docker 第三方服务..."
docker compose -f docker/docker-compose-base.yml up -d

echo "等待 MySQL 健康..."
until docker exec docker-mysql-1 mysqladmin ping -uroot -pinfini_rag_flow --silent 2>/dev/null; do
    sleep 1
done
echo "  MySQL    -> healthy"

echo "等待 Elasticsearch 健康（120s 超时）..."
ES_START=$(date +%s)
ES_TIMEOUT=120
until curl -sf --max-time 2 -u elastic:infini_rag_flow http://localhost:1200/ > /dev/null 2>&1; do
    if [ $(( $(date +%s) - ES_START )) -gt $ES_TIMEOUT ]; then
        echo "  Elasticsearch 启动超时!"
        exit 1
    fi
    docker ps --format "{{.Names}}" | grep -q docker-es01-1 || true
    sleep 2
done
echo "  Elasticsearch -> healthy"

echo "等待 Redis 健康..."
until docker exec docker-redis-1 redis-cli -a infini_rag_flow ping > /dev/null 2>&1; do
    sleep 1
done
echo "  Redis      -> healthy"

echo "等待 MinIO 健康..."
until curl -sf --max-time 3 http://localhost:9000/minio/health/live > /dev/null 2>&1; do
    sleep 1
done
echo "  MinIO      -> healthy"

echo "Docker 第三方服务全部就绪: MySQL, Redis, MinIO, Elasticsearch"

# -----------------------------------------------------------------------
# 2. 启动 MinerU API
# -----------------------------------------------------------------------
echo "[2/5] 启动 MinerU API (http://localhost:8005)..."
cd /data/mineru
docker compose --profile api up -d
cd /data/ragflow

echo "等待 MinerU API 就绪..."
MINERU_START=$(date +%s)
MINERU_TIMEOUT=60
until curl -sf --max-time 3 http://localhost:8005/openapi.json > /dev/null 2>&1; do
    if [ $(( $(date +%s) - MINERU_START )) -gt $MINERU_TIMEOUT ]; then
        echo "  MinerU 启动超时，跳过"
        break
    fi
    sleep 2
done
echo "  MinerU     -> http://localhost:8005"

# -----------------------------------------------------------------------
# 3. 设置 Python 环境
# -----------------------------------------------------------------------
echo "[3/5] 配置 Python 环境..."
cd /data/ragflow
source .venv/bin/activate
export PYTHONPATH=/data/ragflow

export MINERU_APISERVER=http://127.0.0.1:8005
export MINERU_BACKEND=vlm-http-client
export MINERU_DELETE_OUTPUT=0

echo "  MINERU_APISERVER=$MINERU_APISERVER"
echo "  PYTHONPATH=$PYTHONPATH"

# -----------------------------------------------------------------------
# 4. 启动 RagFlow 服务
# -----------------------------------------------------------------------
echo "[4/5] 启动 RagFlow 服务..."

JEMALLOC=$(pkg-config --variable=libdir jemalloc 2>/dev/null)/libjemalloc.so
if [ ! -f "$JEMALLOC" ]; then
    echo "  jemalloc 未找到，跳过 LD_PRELOAD"
    JEMALLOC=""
fi

echo "  -> task_executor (后台运行)..."
python rag/svr/task_executor.py 60 &
TASK_PID=$!

sleep 3

echo "  -> ragflow_server :9380 (后台运行)..."
python api/ragflow_server.py &
API_PID=$!

sleep 3

echo "  -> admin_server :9381 (后台运行)..."
python admin/server/admin_server.py &
ADMIN_PID=$!

# -----------------------------------------------------------------------
# 5. 验证服务端口
# -----------------------------------------------------------------------
echo "[5/5] 验证服务端口..."
sleep 3

for port in 9380 9381; do
    if ss -tlnp 2>/dev/null | grep -q ":$port "; then
        echo "  端口 $port  -> LISTEN"
    else
        echo "  端口 $port  -> 未监听 (可能启动失败)"
    fi
done

echo ""
echo "=========================================="
echo "RagFlow 本地源码服务已启动"
echo "=========================================="
echo "  Web UI:       http://localhost:9380"
echo "  Admin UI:     http://localhost:9381"
echo "  MinerU API:   http://localhost:8005"
echo "  MySQL:        localhost:5455"
echo "  Redis:        localhost:6379"
echo "  Elasticsearch: localhost:1200"
echo "  MinIO:        localhost:9000"
echo ""
echo "默认管理员账号: admin@sq.com / admin"
echo ""
echo "停止所有服务:"
echo "  kill $TASK_PID $API_PID $ADMIN_PID"
echo "=========================================="

wait
