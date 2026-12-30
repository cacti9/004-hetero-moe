#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export TMPDIR=$PWD LIBRARY_PATH=/opt/cuda/lib CUDA_VISIBLE_DEVICES='' GIT_OPTIONAL_LOCKS=0
unset CUDAARCHS NVCC_PREPEND_FLAGS NVCC_APPEND_FLAGS
pin=b9761d8d944888a0b8de5b568f7e4b24e1f1580d
base=../T003/basalt
[[ $(git -C "$base" rev-parse HEAD) == "$pin" ]]
[[ $(cmake --version | head -1) == 'cmake version 4.5.2' && $(g++ -dumpfullversion) == 16.2.1 ]]
/opt/cuda/bin/nvcc --version | grep 'V13.5.79'
if [[ ! -d src ]]; then
 mkdir src
 git -C "$base" archive "$pin" | tar xf - -C src
 cp -a "$base/.git" src/
fi
[[ $(git -C src rev-parse HEAD) == "$pin" && -z $(git -C src status --porcelain) ]]
# Force skips CUDA ABI executable AND native-arch detection; also target sm_120 during compiler identification.
seed=build/CMakeFiles/4.5.2
export NVCC_PREPEND_FLAGS=-arch=sm_120
cmake -S src -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120 \
 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCUDAToolkit_ROOT=/opt/cuda \
 -DCMAKE_CUDA_COMPILER_FORCED=ON -DCMAKE_CUDA_COMPILER_WORKS=ON \
 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DFETCHCONTENT_FULLY_DISCONNECTED=ON \
 -DBASALT_MODELS=mistral5 -DBASALT_PYTHON_ENV=OFF -DBASALT_BIN_DIR="$PWD/bin" \
 -DBUILD_TESTING=OFF -DPEER_ADA=OFF -DPEER_AMPERE=OFF
unset NVCC_PREPEND_FLAGS
[[ ! -e "$seed"/CMakeDetermineCompilerABI_CUDA.bin ]]
ninja -C build -t commands basalt > stock.commands
if [[ ${1:-} == configure ]]; then exit 0; fi
ninja -C build -j3 basalt
sha256sum bin/basalt > control.sha256
readelf -d bin/basalt > control.dynamic
