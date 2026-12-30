#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $PWD == /lab && $HOME == /lab/home && $1 =~ ^(stock|trace|test)$ ]]
exec >>"logs/$1.log" 2>&1
trap 'echo exit=$?' EXIT
for path in / /pin /probe /usr /opt/cuda /dev /proc; do
    [[ $(findmnt -nr -o VFS-OPTIONS -T "$path") =~ (^|,)ro(,|$) ]]
done
ls -la /dev
[[ ! -e /sys && ! -e /dev/dri && ! -e /dev/tenstorrent && ! -e /dev/nvidia0 && ! -e /dev/kfd ]]
[[ $(awk -F: 'NR>2 {gsub(/ /,"",$1); print $1}' /proc/net/dev) == lo ]]
[[ $(wc -l </proc/net/route) == 1 ]]
pin=b9761d8d944888a0b8de5b568f7e4b24e1f1580d
[[ $(git -C /pin rev-parse HEAD) == "$pin" && -z $(git -C /pin status --porcelain) ]]
ulimit -v 6291456
ulimit -c 0
if [[ $1 == stock ]]; then
    cmake --version; ninja --version; nvcc --version; g++ --version
    cp -a /pin src
    [[ -z $(git -C src status --porcelain) ]]
    nice -n 10 ionice -c 3 cmake -S /lab/src -B /lab/build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120 \
        -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCUDAToolkit_ROOT=/opt/cuda \
        -DBASALT_MODELS=deepseek41 -DBASALT_PYTHON_ENV=OFF -DBASALT_BIN_DIR=/lab/stage/bin \
        -DBUILD_TESTING=OFF -DPEER_ADA=ON -DPEER_AMPERE=OFF
    git -C src archive HEAD assets data docs serve tools LICENSE README.md THIRD_PARTY_LICENSES pyproject.toml uv.lock | tar -xf - -C stage
elif [[ $1 == trace ]]; then
    [[ $(git -C src rev-parse HEAD) == "$pin" && -z $(git -C src status --porcelain) ]]
    git -C src apply --check /probe/trace.patch
    git -C src apply /probe/trace.patch
    cp /probe/ista_trace.hpp src/include/basalt/core/
    git -C src diff --check
    git -C src status --porcelain
    sha256sum /probe/{trace.patch,ista_trace.hpp} > logs/inputs.sha256
else
    exec bash /probe/test.sh
fi
TIMEFORMAT='Build wall %3R s; user %3U s; sys %3S s'
time nice -n 10 ionice -c 3 cmake --build /lab/build --parallel 4 --target basalt basalt-vision
stage/bin/basalt --version
stage/bin/basalt --list-flags > "logs/$1.flags"
stage/bin/basalt --help > "logs/$1.help" 2>&1
sha256sum stage/bin/{basalt,basalt-vision} | tee "logs/$1.sha256"
cuobjdump --list-elf stage/bin/basalt > "logs/$1.cubins"
[[ -z $(git -C /pin status --porcelain) ]]
touch "logs/$1.ok"
