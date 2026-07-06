#!/bin/bash
# RAGFlow 管理后台服务启动脚本
# admin@ragflow.io
cd /data/ragflow

# 激活虚拟环境
source .venv/bin/activate

# 设置 Python 路径
export PYTHONPATH=$(pwd)

# 启动管理后台服务（端口 9381）
python admin/server/admin_server.py;

管理员界面默认账户
在 /data/ragflow 这个项目里，管理员界面（Admin UI）的默认账号密码是：
用户名：admin@ragflow.io
密码：admin
docker compose -f docker/docker-compose-base.yml up -d



JEMALLOC_PATH=$(pkg-config --variable=libdir jemalloc)/libjemalloc.so;
LD_PRELOAD=$JEMALLOC_PATH python rag/svr/task_executor.py 1;

python api/ragflow_server.py;

uv pip install reportlab --no-config --default-index https://pypi.org/simple

# 查看是谁占用了 1200 端口
sudo lsof -i :1200
# 或者
sudo netstat -tulnp | grep 1200

# 如果是旧的 Elasticsearch 容器，停止它
docker ps | grep es01
docker stop <容器ID>

1. 查看所有用户
-- 查看用户表的所有数据SELECT id, email, nickname, is_superuser, create_time FROM user ORDER BY create_time;
2. 查看特定用户
-- 按邮箱查找SELECT * FROM user WHERE email = 'admin@admin.com';-- 按 ID 查找SELECT * FROM user WHERE id = 'b7759d54150611f19ce4efadfcfaa968';
3. 删除用户（完整流程）
删除用户需要删除多个关联表的数据：
-- 第一步：删除用户的租户关系DELETE FROM user_tenant WHERE user_id = 'xxx用户ID';-- 第二步：删除租户数据（如果是管理员）DELETE FROM tenant WHERE id = 'xxx用户ID';-- 第三步：删除租户的 LLM 配置DELETE FROM tenant_llm WHERE tenant_id = 'xxx用户ID';-- 第四步：删除用户本身DELETE FROM user WHERE id = 'xxx用户ID';
4. 批量删除多个用户
-- 删除多个用户（用 IN 语句）DELETE FROM user_tenant WHERE user_id IN ('id1', 'id2', 'id3');DELETE FROM tenant WHERE id IN ('id1', 'id2', 'id3');DELETE FROM tenant_llm WHERE tenant_id IN ('id1', 'id2', 'id3');DELETE FROM user WHERE id IN ('id1', 'id2', 'id3');
5. 实际操作示例
# 连接到 MySQLdocker exec -it docker-mysql-1 mysql -uroot -pinfini_rag_flow rag_flow# 或者直接执行 SQLdocker exec docker-mysql-1 mysql -uroot -pinfini_rag_flow rag_flow -e "你的SQL语句"
6. 完整示例（删除重复的 admin@admin.com）
-- 1. 先查看要删除的用户SELECT id, email, nickname, create_time FROM user WHERE email = 'admin@admin.com';-- 2. 假设要删除 ID 为 'e8be9afe150c11f19ce4efadfcfaa968' 的用户SET @user_id = 'e8be9afe150c11f19ce4efadfcfaa968';-- 3. 删除关联数据DELETE FROM user_tenant WHERE user_id = @user_id;DELETE FROM tenant WHERE id = @user_id;DELETE FROM tenant_llm WHERE tenant_id = @user_id;DELETE FROM user WHERE id = @user_id;-- 4. 确认删除结果SELECT id, email, nickname FROM user;
7. 安全提示
-- 删除前先备份（可选）CREATE TABLE user_backup AS SELECT * FROM user;-- 使用事务（推荐）START TRANSACTION;DELETE FROM user WHERE id = 'xxx';-- 检查结果，如果正确就提交COMMIT;-- 如果错误就回滚-- ROLLBACK;
这样你就可以安全地管理用户数据了！

(ragflow) (base) root@9gpu-com:/data/ragflow# docker compose -f docker/docker-compose.yml up -d
[+] up 4/4
 ✔ Contain... Recreated                                                                                             1.5ss
 ✘ Contain... Error response from daemon: cannot stop container: 36516c1ecfcc4493b2baaeb07fe304100ec7ba94d5e70e4e8cfca9856e844626: permission denied 17.5sate                                                                                17.5s
 ✘ Contain... Error response from daemon: cannot stop container: 4e28a53f592d162b89c4a9960d8eb1b370f5ff8875b684453c91a037fd56a660: permission denied 17.5s
 ✘ Contain... Error response from daemon: cannot stop container: 1671daa4e4089a251fb733766430254535f41b97b3cb1e14e310575d86957f02: permission denied 17.5s
Error response from daemon: cannot stop container: 4e28a53f592d162b89c4a9960d8eb1b370f5ff8875b684453c91a037fd56a660: permission denied
(ragflow) (base) root@9gpu-com:/data/ragflow# docker compose -f docker/docker-compose-base.yml down
[+] down 7/7
 ✘ Container docker-minio-1              Error Error while Stopping                                                 15.1s
 ✘ Container docker-redis-1              Error Error while Stopping                                                 15.1s
 ✔ Container 36516c1ecfcc_docker-minio-1 Removed                                                                    0.5ss
 ✘ Container docker-mysql-1              Error Error while Stopping                                                 15.1s
 ✔ Container docker-es01-1               Removed                                                                    0.5ss
 ✔ Container 1671daa4e408_docker-redis-1 Removed                                                                    0.5ss
 ✔ Container 4e28a53f592d_docker-mysql-1 Removed                                                                    0.5ss
Error response from daemon: cannot stop container: 1671daa4e4089a251fb733766430254535f41b97b3cb1e14e310575d86957f02: permission denied
(ragflow) (base) root@9gpu-com:/data/ragflow# docker ps | grep mysql
4e28a53f592d   mysql:8.0.39                                       "docker-entrypoint.s…"   46 hours ago   Up 2 hours (healthy)   33060/tcp, 0.0.0.0:5455->3306/tcp, [::]:5455->3306/tcp            docker-mysql-1
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo lsof -i :5455
COMMAND    PID USER   FD   TYPE DEVICE SIZE/OFF NODE NAME
docker-pr 3277 root    7u  IPv4  31134      0t0  TCP *:5455 (LISTEN)
docker-pr 3283 root    7u  IPv6  31135      0t0  TCP *:5455 (LISTEN)
(ragflow) (base) root@9gpu-com:/data/ragflow# kill -9 3277
(ragflow) (base) root@9gpu-com:/data/ragflow# kill -9 3283
(ragflow) (base) root@9gpu-com:/data/ragflow# docker compose -f docker/docker-compose-base.yml down
[+] down 3/3
 ✘ Container docker-mysql-1 Error Error while Stopping                                                              15.9s
 ✘ Container docker-minio-1 Error Error while Stopping                                                              15.9s
 ✘ Container docker-redis-1 Error Error while Stopping                                                              15.9s
Error response from daemon: cannot stop container: 36516c1ecfcc4493b2baaeb07fe304100ec7ba94d5e70e4e8cfca9856e844626: permission denied
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo docker rm -f docker-mysql-1 docker-minio-1 docker-redis-1
Error response from daemon: cannot remove container "docker-mysql-1": could not kill container: permission denied
Error response from daemon: cannot remove container "docker-minio-1": could not kill container: permission denied
Error response from daemon: cannot remove container "docker-redis-1": could not kill container: permission denied
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo systemctl restart docker
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo docker compose -f docker/docker-compose-base.yml down
[+] down 3/3
 ✘ Container docker-redis-1 Error Error while Stopping                                                              18.6s
 ✘ Container docker-minio-1 Error Error while Stopping                                                              18.6s
 ✘ Container docker-mysql-1 Error Error while Stopping                                                              18.6s
Error response from daemon: cannot stop container: 1671daa4e4089a251fb733766430254535f41b97b3cb1e14e310575d86957f02: permission denied
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo systemctl stop docker
Warning: Stopping docker.service, but it can still be activated by:
  docker.socket
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo ls /var/lib/docker/containers/
038d824109b725b278029ffddf3062cd781a31f4e8e37bade4641c2dbffc66af
3af4c09f6aebe5fb0a7f36ca96b62761fe6c50974b9d90ebec834609811a859c
4738be29fa43529630733f36b7e011b2ce3b95457ba20dbae2ec4e7aaab045b3
ceb4bec135e5af168cb432be6a0915b59c15a8457123978fc2b940a4b59be28e
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo rm -rf /var/lib/docker/containers/36516c1ecfcc* /var/lib/docker/containers/4e28a53f592d* /var/lib/docker/containers/1671daa4e408*
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo systemctl start docker
(ragflow) (base) root@9gpu-com:/data/ragflow# docker ps -a
CONTAINER ID   IMAGE                                              COMMAND                   CREATED        STATUS                 PORTS                                                             NAMES
4e28a53f592d   mysql:8.0.39                                       "docker-entrypoint.s…"   46 hours ago   Up 2 hours (healthy)   33060/tcp, 0.0.0.0:5455->3306/tcp, [::]:5455->3306/tcp            docker-mysql-1
36516c1ecfcc   quay.io/minio/minio:RELEASE.2025-06-13T11-33-47Z   "/usr/bin/docker-ent…"   2 days ago     Up 2 hours (healthy)   0.0.0.0:9000-9001->9000-9001/tcp, [::]:9000-9001->9000-9001/tcp   docker-minio-1
1671daa4e408   valkey/valkey:8                                    "docker-entrypoint.s…"   2 days ago     Up 2 hours (healthy)   0.0.0.0:6379->6379/tcp, [::]:6379->6379/tcp                       docker-redis-1
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo systemctl stop docker
Warning: Stopping docker.service, but it can still be activated by:
  docker.socket
(ragflow) (base) root@9gpu-com:/data/ragflow# ps aux | grep dockerd
root        1836  5.0  1.1 3362956 24012 ?       Ssl  15:23   7:04 dockerd --group docker --exec-root=/run/snap.docker --data-root=/var/snap/docker/common/var-lib-docker --pidfile=/run/snap.docker/docker.pid --config-file=/var/snap/docker/3377/config/daemon.json
root      111700  0.0  0.1  12300  2048 pts/3    S+   17:43   0:00 grep --color=auto dockerd
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo rm -rf /var/lib/docker/containers/*
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo rm -rf /var/lib/docker/overlay2/*
sudo rm -rf /var/lib/docker/volumes/*
(ragflow) (base) root@9gpu-com:/data/ragflow# docker ps -a
CONTAINER ID   IMAGE                                              COMMAND                   CREATED        STATUS                 PORTS                                                             NAMES
4e28a53f592d   mysql:8.0.39                                       "docker-entrypoint.s…"   46 hours ago   Up 2 hours (healthy)   33060/tcp, 0.0.0.0:5455->3306/tcp, [::]:5455->3306/tcp            docker-mysql-1
36516c1ecfcc   quay.io/minio/minio:RELEASE.2025-06-13T11-33-47Z   "/usr/bin/docker-ent…"   2 days ago     Up 2 hours (healthy)   0.0.0.0:9000-9001->9000-9001/tcp, [::]:9000-9001->9000-9001/tcp   docker-minio-1
1671daa4e408   valkey/valkey:8                                    "docker-entrypoint.s…"   2 days ago     Up 2 hours (healthy)   0.0.0.0:6379->6379/tcp, [::]:6379->6379/tcp                       docker-redis-1
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo systemctl stop docker
sudo systemctl disable docker.socket
Warning: Stopping docker.service, but it can still be activated by:
  docker.socket
Removed /etc/systemd/system/sockets.target.wants/docker.socket.
(ragflow) (base) root@9gpu-com:/data/ragflow# ps aux | grep dockerd
sudo kill -9 1836   # 杀掉 Snap Docker 守护进程
root        1836  5.0  0.0 3362956 1356 ?        Ssl  15:23   7:09 dockerd --group docker --exec-root=/run/snap.docker --data-root=/var/snap/docker/common/var-lib-docker --pidfile=/run/snap.docker/docker.pid --config-file=/var/snap/docker/3377/config/daemon.json
root      112139  0.0  0.1  12300  2304 pts/3    S+   17:44   0:00 grep --color=auto dockerd
(ragflow) (base) root@9gpu-com:/data/ragflow# sudo rm -rf /var/snap/docker/common/var-lib-docker/containers/*
sudo rm -rf /var/snap/docker/common/var-lib-docker/overlay2/*
sudo rm -rf /var/snap/docker/common/var-lib-docker/volumes/*
(ragflow) (base) root@9gpu-com:/data/ragflow# docker ps -a
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
(ragflow) (base) root@9gpu-com:/data/ragflow# 

# 先touch一个前端文件让缓存失效
touch /data/ragflow/web/src/App.tsx
# 然后正常构建（不加--no-cache）
docker build -t rag-gpu-local:v13 /data/ragflow

整版（显示全部四个厂商 Tongyi-Qianwen / Ollama / VLLM / GPUStack）：
docker build --build-arg NEED_MIRROR=1 -t rag-gpu-local:v12 .
HIDE_TONGYI 默认为 0，不需要显式写。构建完成后重启容器即可：
docker compose up -d
隐藏 Tongyi-Qianwen 的版本（只剩 Ollama / VLLM / GPUStack）：
docker build --build-arg NEED_MIRROR=1 --build-arg HIDE_TONGYI=1 -t rag-gpu-local:v12-no-tongyi .

构建命令
# 有 Qwen 版本（默认，含通义千问 DashScope API）
docker build \
  --build-arg NO_QWEN=0 \
  --build-arg HIDE_TONGYI=0 \
  --build-arg NEED_MIRROR=1 \
  -t ragflow:with-qwen .
# 无 Qwen 版本（无 dashscope SDK，前端不显示通义千问）
docker build \
  --build-arg NO_QWEN=1 \
  --build-arg HIDE_TONGYI=1 \
  --build-arg NEED_MIRROR=1 \
  -t ragflow:no-qwen .



Docker 启动
在 docker/.env 中设置：
DECRYPT_HOST=172.16.106.126
DECRYPT_PORT=8060
DECRYPT_UNAME=restful
DECRYPT_UPWD=df8866rest
源码启动
在 conf/service_conf.yaml 中设置：
decrypt:
  host: '172.16.106.126'
  port: 8060
  uname: 'restful'
  upwd: 'df8866rest'
环境变量的优先级高于配置文件，方便在不同环境切换。


配置方式
Docker 启动 (docker/.env)：
FIRERED_OCR_HOST=172.16.106.126
FIRERED_OCR_PORT=7003
源码启动 (conf/service_conf.yaml)：
firered_ocr:
  host: '172.16.106.126'
  port: 7003
  endpoint: '/ocr'