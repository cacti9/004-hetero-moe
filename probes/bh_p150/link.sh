#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.scratch/T376"
export TMPDIR=$PWD
cmake -S src -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120 \
 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCUDAToolkit_ROOT=/opt/cuda \
 -DBASALT_MODELS=deepseek41 -DBASALT_PYTHON_ENV=OFF -DBASALT_BIN_DIR="$PWD/bin" \
 -DBUILD_TESTING=OFF -DPEER_ADA=OFF -DPEER_AMPERE=OFF
cmake --build build --parallel 7 --target basalt
cp -a src/{data,serve,assets,tools,docs,README.md,LICENSE,THIRD_PARTY_LICENSES,pyproject.toml,uv.lock} .
sha256sum bin/basalt data/profiles/* > linked.sha256
