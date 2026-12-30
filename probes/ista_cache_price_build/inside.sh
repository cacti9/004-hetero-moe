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
echo 'c439a72f1bbe0c37c46f5971437d6c130d1d2425cbda835317ebdf1967b1aa8a  /probe/manifest' | sha256sum -c -
[[ $(find /probe/overlay -type f | wc -l) == 7 ]]
(cd /probe/overlay && sha256sum -c /probe/manifest)
sha256sum /usr/bin/{g++,gcc,ld,ninja,cmake} /opt/cuda/bin/nvcc > logs/toolchain.sha256
git -C /src rev-parse HEAD > logs/pin
cp -a /probe/overlay/. /src/
git -C /src diff --check
git -C /src status --porcelain > logs/source-status
git -C /src diff > logs/overlay.patch
cmake -S /src -B /lab/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120 \
    -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCUDAToolkit_ROOT=/opt/cuda \
    -DBASALT_MODELS=deepseek41 -DBASALT_PYTHON_ENV=OFF -DBASALT_BIN_DIR=/lab/bin \
    -DBUILD_TESTING=OFF -DPEER_ADA=OFF -DPEER_AMPERE=OFF
cmake --build /lab/build --parallel 4 --target basalt
mkdir -p data/profiles
cp /src/data/profiles/deepseek41-{40x384,dspark-3x128}.prof data/profiles/
readelf -h -l -d bin/basalt > logs/readelf
sha256sum probe/{build.sh,inside.sh,manifest} $(find probe/overlay -type f | LC_ALL=C sort) logs/{pin,toolchain.sha256,source-status,overlay.patch,readelf} build/{build.ninja,CMakeCache.txt} data/profiles/* bin/basalt > logs/build.sha256
printf 'verified private link only; engine not launched\n'
