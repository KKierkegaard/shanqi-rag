#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WHEEL_DIR="${ROOT_DIR}/docker/torch_wheels"

TORCH_SPEC="${TORCH_SPEC:-torch==2.5.1}"
PYTORCH_INDEX_URL="${PYTORCH_INDEX_URL:-https://mirrors.aliyun.com/pytorch-wheels/cu121}"
PYPI_INDEX_URL="${PYPI_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple}"
PYTHON_VERSION="${PYTHON_VERSION:-310}"
PYTHON_ABI="${PYTHON_ABI:-cp310}"
PLATFORMS=(${PLATFORMS:-manylinux2014_x86_64 manylinux_2_17_x86_64 manylinux1_x86_64 linux_x86_64})

mkdir -p "${WHEEL_DIR}"

platform_args=()
for platform in "${PLATFORMS[@]}"; do
  platform_args+=(--platform "${platform}")
done

python3 -m pip download \
  --dest "${WHEEL_DIR}" \
  --index-url "${PYTORCH_INDEX_URL}" \
  --extra-index-url "${PYPI_INDEX_URL}" \
  --python-version "${PYTHON_VERSION}" \
  --implementation cp \
  --abi "${PYTHON_ABI}" \
  --only-binary=:all: \
  "${platform_args[@]}" \
  "${TORCH_SPEC}"

find "${WHEEL_DIR}" -maxdepth 1 -type f -name '*.whl' -printf '%f\n' | sort
