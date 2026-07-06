FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DOC_GEN_ROOT=/app \
    VENV_PATH=/opt/venv

WORKDIR /app

# 1. 安装系统依赖和 LibreOffice
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice \
    libreoffice-writer \
    libreoffice-impress \
    libreoffice-calc \
    fonts-dejavu \
    fonts-liberation \
    fonts-noto-cjk \
    locales \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# 2. 中文环境
RUN sed -i '/zh_CN.UTF-8/s/^# //g' /etc/locale.gen && locale-gen
ENV LANG=zh_CN.UTF-8
ENV LANGUAGE=zh_CN:zh
ENV LC_ALL=zh_CN.UTF-8

# 3. 先拷离线依赖
COPY wheelhouse312 /tmp/wheelhouse312
COPY requirements_offline_312.txt /tmp/requirements_offline_312.txt

# 4. 创建虚拟环境并离线安装 Python 依赖
RUN python3.12 -m venv ${VENV_PATH} && \
    ${VENV_PATH}/bin/pip install --no-index --find-links=/tmp/wheelhouse312 -r /tmp/requirements_offline_312.txt

# 5. 让容器默认使用 venv 里的 python/pip
ENV PATH="${VENV_PATH}/bin:${PATH}"

# 6. 拷项目源码
COPY . /app

# 7. 运行时目录
RUN mkdir -p /app/runtime/preview /app/runtime/output

EXPOSE 5000

CMD ["python", "app.py"]