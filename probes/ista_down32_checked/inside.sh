#!/bin/bash
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 6291456
[[ $PWD == /lab && $HOME == /lab/home && ! -e /sys && ! -e /dev/nvidia0 && ! -e /dev/tenstorrent && ! -e build ]]
for path in / /probe /usr /opt/cuda /dev /proc; do
    [[ $(findmnt -nr -o VFS-OPTIONS -T "$path") =~ (^|,)ro(,|$) ]]
done
[[ $(wc -l </proc/net/route) == 1 ]]
[[ $(git -C /src rev-parse HEAD) == b9761d8d944888a0b8de5b568f7e4b24e1f1580d && -z $(git -C /src status --porcelain) ]]
echo 'ca5691f527334231fd212adbbe13475a7aec20068603308b499725e2a6c784f6  /probe/down32.hpp' | sha256sum -c -
sha256sum /usr/bin/{g++,gcc,ld,ninja,cmake} /opt/cuda/bin/nvcc > logs/toolchain.sha256
git -C /src rev-parse HEAD > logs/pin
python3 -IBS /probe/prepare.py
git -C /src diff --check
git -C /src diff > logs/overlay.patch
[[ $(git -C /src diff --name-only) == $'src/kernels/cpu/iq_avx512.cpp\nsrc/kernels/cpu/pool.cpp\nsrc/kernels/cpu/pool_native.cpp\nsrc/program/generate.cpp' ]]
cmake -S /src -B /lab/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120 \
    -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCUDAToolkit_ROOT=/opt/cuda \
    -DBASALT_MODELS=deepseek41 -DBASALT_PYTHON_ENV=OFF -DBASALT_BIN_DIR=/lab/bin \
    -DBUILD_TESTING=OFF -DPEER_ADA=OFF -DPEER_AMPERE=OFF
cmake --build /lab/build --parallel 4 --target basalt
grep -aq LAB266_IQ1S_DOWN bin/basalt
mkdir -p data/profiles
cp /src/data/profiles/deepseek41-{40x384,dspark-3x128}.prof data/profiles/
sha256sum /probe/* logs/{pin,toolchain.sha256,overlay.patch} build/{build.ninja,CMakeCache.txt} data/profiles/* bin/basalt > logs/build.sha256
readelf -d bin/basalt > logs/dynamic
objdump -Cd build/CMakeFiles/kernels_cpu.dir/src/kernels/cpu/iq_avx512.cpp.o > logs/iq.asm
printf 'verified private link only\n'
