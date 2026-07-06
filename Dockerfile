# base stage
FROM ubuntu:22.04 AS base
USER root
SHELL ["/bin/bash", "-c"]

ARG NEED_MIRROR=1
ARG APT_MIRROR=http://mirrors.aliyun.com
ARG INSTALL_LOCAL_OFFICE=1
ARG INSTALL_TEXLIVE=1

WORKDIR /ragflow

# Copy models downloaded via download_deps.py
RUN mkdir -p /ragflow/rag/res/deepdoc /root/.ragflow
RUN --mount=type=bind,from=infiniflow/ragflow_deps:latest,source=/huggingface.co,target=/huggingface.co \
    cp /huggingface.co/InfiniFlow/huqie/huqie.txt.trie /ragflow/rag/res/ && \
    tar --exclude='.*' -cf - \
        /huggingface.co/InfiniFlow/text_concat_xgb_v1.0 \
        /huggingface.co/InfiniFlow/deepdoc \
        | tar -xf - --strip-components=3 -C /ragflow/rag/res/deepdoc

# https://github.com/chrismattmann/tika-python
RUN --mount=type=bind,from=infiniflow/ragflow_deps:latest,source=/,target=/deps \
    cp -r /deps/nltk_data /root/ && \
    cp /deps/tika-server-standard-3.0.0.jar /deps/tika-server-standard-3.0.0.jar.md5 /ragflow/ && \
    cp /deps/cl100k_base.tiktoken /ragflow/9b5ad71b2ce5302211f9c61530b329a4922fc6a4

ENV TIKA_SERVER_JAR="file:///ragflow/tika-server-standard-3.0.0.jar"
ENV DEBIAN_FRONTEND=noninteractive

RUN --mount=type=cache,id=ragflow_apt,target=/var/cache/apt,sharing=locked \
    if [ "$NEED_MIRROR" == "1" ]; then \
        sed -i "s|http://ports.ubuntu.com|${APT_MIRROR}|g" /etc/apt/sources.list; \
        sed -i "s|http://archive.ubuntu.com|${APT_MIRROR}|g" /etc/apt/sources.list; \
        sed -i "s|http://security.ubuntu.com|${APT_MIRROR}|g" /etc/apt/sources.list; \
    fi; \
    rm -f /etc/apt/apt.conf.d/docker-clean && \
    echo 'Binary::apt::APT::Keep-Downloaded-Packages "true";' > /etc/apt/apt.conf.d/keep-cache && \
    chmod 1777 /tmp && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        libglib2.0-0 libglx-mesa0 libgl1 \
        pkg-config libicu-dev libgdiplus \
        default-jdk \
        libatk-bridge2.0-0 \
        libpython3-dev libgtk-4-1 libnss3 xdg-utils libgbm-dev \
        libjemalloc-dev \
        python3-pip pipx nginx unzip curl wget git vim less \
        ghostscript pandoc \
        locales tzdata fonts-dejavu fonts-liberation fonts-noto-cjk && \
    if [ "$INSTALL_TEXLIVE" == "1" ]; then \
        apt-get install -y texlive; \
    fi && \
    if [ "$INSTALL_LOCAL_OFFICE" == "1" ]; then \
        apt-get install -y libreoffice && \
        echo "/usr/lib/libreoffice/program/" > /etc/ld.so.conf.d/libreoffice.conf && \
        ldconfig && \
        echo 'SAL_NO_XINITTHREADS=true' >> /etc/environment && \
        echo 'SAL_ENABLE_FILE_LOCKING=0' >> /etc/environment && \
        echo 'SAL_VCL_SVPLUGIN=TRUE' >> /etc/environment; \
    fi && \
    sed -i '/zh_CN.UTF-8/s/^# //g' /etc/locale.gen && \
    locale-gen && \
    fc-cache -f

# # pip 仍可走镜像；uv 不写全局镜像配置
# RUN if [ "$NEED_MIRROR" == "1" ]; then \
#     pip3 config set global.index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple && \
#     pip3 config set global.extra-index-url https://pypi.org/simple && \
#     pip3 config set global.trusted-host "mirrors.tuna.tsinghua.edu.cn pypi.org files.pythonhosted.org"; \
# fi; \
# python3 -m pip install --no-cache-dir uv

RUN if [ "$NEED_MIRROR" == "1" ]; then \
    pip3 config set global.index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple && \
    pip3 config set global.extra-index-url https://pypi.org/simple && \
    pip3 config set global.trusted-host "mirrors.tuna.tsinghua.edu.cn pypi.org files.pythonhosted.org"; \
fi

COPY uv /usr/local/bin/uv
RUN chmod +x /usr/local/bin/uv && uv --version

ENV PYTHONDONTWRITEBYTECODE=1 DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1
ENV LANG=zh_CN.UTF-8 LANGUAGE=zh_CN:zh LC_ALL=zh_CN.UTF-8
ENV PATH=/root/.local/bin:$PATH

RUN --mount=type=cache,id=ragflow_apt,target=/var/cache/apt,sharing=locked \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get purge -y nodejs npm cargo && \
    apt-get autoremove -y && \
    apt-get update && \
    apt-get install -y --no-install-recommends nodejs

RUN rm -rf /root/.rustup /root/.cargo && \
    apt-get update && apt-get install -y --no-install-recommends curl build-essential && \
    curl -fsSL https://sh.rustup.rs -o /tmp/rustup-init.sh && \
    chmod +x /tmp/rustup-init.sh && \
    RUSTUP_DIST_SERVER=https://rsproxy.cn \
    RUSTUP_UPDATE_ROOT=https://rsproxy.cn/rustup \
    /tmp/rustup-init.sh -y --profile minimal --no-modify-path && \
    rm /tmp/rustup-init.sh && \
    /root/.cargo/bin/rustup set auto-self-update disable && \
    echo 'export PATH="/root/.cargo/bin:${PATH}"' >> /root/.bashrc

ENV PATH="/root/.cargo/bin:${PATH}"

RUN cargo --version && rustc --version

RUN --mount=type=cache,id=ragflow_apt,target=/var/cache/apt,sharing=locked \
    curl https://packages.microsoft.com/keys/microsoft.asc | apt-key add - && \
    curl https://packages.microsoft.com/config/ubuntu/22.04/prod.list > /etc/apt/sources.list.d/mssql-release.list && \
    apt-get update && \
    arch="$(uname -m)"; \
    if [ "$arch" = "arm64" ] || [ "$arch" = "aarch64" ]; then \
        ACCEPT_EULA=Y apt-get install -y --no-install-recommends unixodbc-dev msodbcsql18; \
    else \
        ACCEPT_EULA=Y apt-get install -y --no-install-recommends unixodbc-dev msodbcsql17; \
    fi || \
    { echo "Failed to install ODBC driver"; exit 1; }

RUN --mount=type=bind,from=infiniflow/ragflow_deps:latest,source=/chrome-linux64-121-0-6167-85,target=/chrome-linux64.zip \
    unzip /chrome-linux64.zip && \
    mv chrome-linux64 /opt/chrome && \
    ln -s /opt/chrome/chrome /usr/local/bin/

RUN --mount=type=bind,from=infiniflow/ragflow_deps:latest,source=/chromedriver-linux64-121-0-6167-85,target=/chromedriver-linux64.zip \
    unzip -j /chromedriver-linux64.zip chromedriver-linux64/chromedriver && \
    mv chromedriver /usr/local/bin/ && \
    rm -f /usr/bin/google-chrome

RUN ubuntu_pool_url="http://archive.ubuntu.com/ubuntu/pool"; \
    if [ "$NEED_MIRROR" == "1" ]; then \
        ubuntu_pool_url="${APT_MIRROR}/ubuntu/pool"; \
    fi; \
    if [ "$(uname -m)" = "x86_64" ]; then \
        wget "${ubuntu_pool_url}/main/o/openssl/libssl1.1_1.1.1f-1ubuntu2_amd64.deb" && \
        dpkg -i libssl1.1_1.1.1f-1ubuntu2_amd64.deb && \
        rm libssl1.1_1.1.1f-1ubuntu2_amd64.deb; \
    elif [ "$(uname -m)" = "aarch64" ]; then \
        wget "${ubuntu_pool_url}/main/o/openssl/libssl1.1_1.1.1f-1ubuntu2_arm64.deb" && \
        dpkg -i libssl1.1_1.1.1f-1ubuntu2_arm64.deb && \
        rm libssl1.1_1.1.1f-1ubuntu2_arm64.deb; \
    fi && \
    ldconfig


# builder stage
FROM base AS builder
USER root

ARG NEED_MIRROR=1
ARG HIDE_TONGYI=0
ARG NO_QWEN=0
ARG PYPI_INDEX_URL=https://pypi.org/simple
ARG PYPI_MIRROR_INDEX_URL=https://mirrors.aliyun.com/pypi/simple
ARG PYPI_MIRROR_FILE_HOST=https://mirrors.aliyun.com/pypi
ARG PYTORCH_INDEX_URL=https://download.pytorch.org/whl/cu121
ARG PYTORCH_MIRROR_INDEX_URL=https://mirrors.aliyun.com/pytorch-wheels/cu121
ARG INSTALL_TORCH=1
ARG TORCH_SPEC=torch==2.5.1+cu121
ARG TORCH_MIRROR_SPEC=torch==2.5.1

WORKDIR /ragflow

COPY pyproject.toml uv.lock ./

# 复用 uv.lock：
# - NEED_MIRROR=1 时，把 lock 里的官方 PyPI 文件地址改到国内镜像
# - 从 uv.lock 删除 graspologic，改用 pip 直接安装本地源码
# - 可选删除 dashscope（NO_QWEN=1 时不装通义千问 SDK）
RUN --mount=type=cache,id=ragflow_uv,target=/root/.cache/uv,sharing=locked \
    if [ "$NEED_MIRROR" == "1" ]; then \
        sed -i "s|https://files.pythonhosted.org|${PYPI_MIRROR_FILE_HOST}|g" uv.lock; \
        sed -i "s|https://pypi.tuna.tsinghua.edu.cn|${PYPI_MIRROR_FILE_HOST}|g" uv.lock; \
        sed -i "s|https://pypi.org/simple|${PYPI_MIRROR_INDEX_URL}|g" uv.lock; \
    else \
        sed -i 's|https://pypi.tuna.tsinghua.edu.cn|https://files.pythonhosted.org|g' uv.lock; \
    fi && \
    python3 <<'PYEOF'
import re
with open("uv.lock", "r") as f:
    content = f.read()
# 1. 删除 [[package]] graspologic 完整块（含 dependencies / files / wheels 各节）
content = re.sub(r"\[\[package\]\]\nname = \"graspologic\"\n.*?(?=\n\[\[package\]\]|\n\[\[dependency-groups\]\]|\Z)", "", content, flags=re.DOTALL)
# 2. 删除 dependency-groups 中所有 graspologic 引用行（有无 git 引用都删）
content = re.sub(r"\n    \{ name = \"graspologic\".*?\},\n", "", content)
# 3. NO_QWEN=1 时删除 dashscope 包块
if "${NO_QWEN}" == "1":
    content = re.sub(r"\[\[package\]\]\nname = \"dashscope\"\n.*?(?=\n\[\[package\]\]|\n\[\[dependency-groups\]\]|\Z)", "", content, flags=re.DOTALL)
    content = re.sub(r"\n    \{ name = \"dashscope\".*?\},\n", "", content)
with open("uv.lock", "w") as f:
    f.write(content)
PYEOF

RUN --mount=type=cache,id=ragflow_uv,target=/root/.cache/uv,sharing=locked \
    pypi_index="${PYPI_INDEX_URL}"; \
    if [ "$NEED_MIRROR" == "1" ]; then \
        pypi_index="${PYPI_MIRROR_INDEX_URL}"; \
    fi; \
    uv sync --python 3.10 --frozen --index-url "${pypi_index}"

COPY docker/torch_wheels /tmp/torch_wheels
RUN --mount=type=cache,id=ragflow_pip,target=/root/.cache/pip,sharing=locked \
    pypi_index="${PYPI_INDEX_URL}"; \
    torch_index="${PYTORCH_INDEX_URL}"; \
    remote_torch_spec="${TORCH_SPEC}"; \
    if [ "$NEED_MIRROR" == "1" ]; then \
        pypi_index="${PYPI_MIRROR_INDEX_URL}"; \
        torch_index="${PYTORCH_MIRROR_INDEX_URL}"; \
        remote_torch_spec="${TORCH_MIRROR_SPEC}"; \
    fi; \
    if [ "$INSTALL_TORCH" != "1" ]; then \
        echo "Skipping explicit torch install."; \
    elif ls /tmp/torch_wheels/*.whl >/dev/null 2>&1; then \
        PIP_CONFIG_FILE=/dev/null .venv/bin/pip install --no-index --find-links /tmp/torch_wheels "${TORCH_SPEC}" || \
        PIP_CONFIG_FILE=/dev/null .venv/bin/pip install --no-index --find-links /tmp/torch_wheels "${TORCH_MIRROR_SPEC}"; \
    else \
        PIP_CONFIG_FILE=/dev/null .venv/bin/pip install \
          --index-url "${torch_index}" \
          --extra-index-url "${pypi_index}" \
          "${remote_torch_spec}"; \
    fi && \
    rm -rf /tmp/torch_wheels

COPY third_party third_party
RUN --mount=type=cache,id=ragflow_uv,target=/root/.cache/uv,sharing=locked \
    pypi_index="${PYPI_INDEX_URL}"; \
    if [ "$NEED_MIRROR" == "1" ]; then \
        pypi_index="${PYPI_MIRROR_INDEX_URL}"; \
    fi; \
    uv pip install ./third_party/graspologic --index-url "${pypi_index}"

COPY web web
COPY docs docs

# Inject frontend filter for Tongyi-Qianwen when HIDE_TONGYI=1 or NO_QWEN=1
RUN if [ "$HIDE_TONGYI" = "1" ] || [ "$NO_QWEN" = "1" ]; then \
    sed -i \
        "s/Object.keys(myLlmList).every((y) => y !== x.name)/Object.keys(myLlmList).every((y) => y !== x.name) \&\& x.name !== 'Tongyi-Qianwen'/g" \
        web/src/hooks/llm-hooks.tsx; \
    fi

RUN --mount=type=cache,id=ragflow_npm,target=/root/.npm,sharing=locked \
    cd web && \
    export NODE_OPTIONS="--max-old-space-size=8192" && \
    npm install && \
    npm run build

COPY .git /ragflow/.git

RUN version_info=$(git describe --tags --match=v* --first-parent --always); \
    echo "RAGFlow version: $version_info"; \
    echo $version_info > /ragflow/VERSION


# production stage
FROM base AS production
USER root

WORKDIR /ragflow

ENV VIRTUAL_ENV=/ragflow/.venv
COPY --from=builder ${VIRTUAL_ENV} ${VIRTUAL_ENV}
ENV PATH="${VIRTUAL_ENV}/bin:${PATH}"

ENV PYTHONPATH=/ragflow/

COPY admin admin
COPY api api
COPY conf conf
COPY deepdoc deepdoc
COPY rag rag
COPY agent agent
COPY graphrag graphrag
COPY agentic_reasoning agentic_reasoning
COPY pyproject.toml uv.lock ./
COPY mcp mcp
COPY plugin plugin
COPY common common
COPY doc_gen_new doc_gen_new
COPY etomd.py ./

COPY docker/service_conf.yaml.template ./conf/service_conf.yaml.template
COPY docker/entrypoint.sh ./
COPY docker/nginx/ragflow.conf /etc/nginx/conf.d/ragflow.conf
COPY docker/nginx/proxy.conf /etc/nginx/proxy.conf
COPY docker/nginx/proxy_main.conf /etc/nginx/proxy_main.conf
COPY docker/nginx/nginx.conf /etc/nginx/nginx.conf
RUN chmod +x ./entrypoint*.sh

COPY --from=builder /ragflow/web/dist /ragflow/web/dist
COPY --from=builder /ragflow/VERSION /ragflow/VERSION

ENTRYPOINT ["./entrypoint.sh"]
