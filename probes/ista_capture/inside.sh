#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $PWD == /lab && $HOME == /lab/home && $1 =~ ^(cached|fresh|test)$ ]]
exec >"logs/$1.log" 2>&1
trap 'echo exit=$?' EXIT
ulimit -v 6291456
ulimit -c 0
for path in / /pin /probe /usr /opt/cuda /dev /proc; do
    [[ $(findmnt -nr -o VFS-OPTIONS -T "$path") =~ (^|,)ro(,|$) ]]
done
pin=b9761d8d944888a0b8de5b568f7e4b24e1f1580d
[[ $(git -C /pin rev-parse HEAD) == "$pin" && -z $(git -C /pin status --porcelain) ]]
git -C /pin apply --check /probe/capture.patch
if [[ $1 == test ]]; then
    g++ -O2 -std=c++20 -Wall -Wextra -Werror /probe/mock.cpp -o mock
    python3 -IBS /probe/test.py
    if [[ -f logs/build.sha256 ]]; then sha256sum -c logs/build.sha256; fi
    exit
fi
if [[ ! -e src ]]; then
    cp -a /pin src
    [[ -z $(git -C src status --porcelain) ]]
    git -C src archive HEAD assets data docs serve tools LICENSE README.md THIRD_PARTY_LICENSES pyproject.toml uv.lock | tar -xf - -C stage
    if [[ $1 == cached ]]; then
        # Clean pin, never copy the patched tree or executable. Force recompile of ALL previously traced TUs.
        cp -a --reflink=auto /cache build
        grep -q '^CMAKE_CUDA_ARCHITECTURES:.*=120$' build/CMakeCache.txt
        grep -q '^PEER_ADA:BOOL=ON$' build/CMakeCache.txt
        awk '/^\+\+\+ b\//{print "src/" substr($2,3)}' /trace.patch | tee logs/rebuild.list
        [[ $(wc -l <logs/rebuild.list) == 5 ]]
        xargs -a logs/rebuild.list touch -c
    else
        cmake -S /lab/src -B /lab/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120 \
            -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DCUDAToolkit_ROOT=/opt/cuda \
            -DBASALT_MODELS=deepseek41 -DBASALT_PYTHON_ENV=OFF -DBASALT_BIN_DIR=/lab/stage/bin \
            -DBUILD_TESTING=OFF -DPEER_ADA=ON -DPEER_AMPERE=OFF
    fi
    echo "$1" > logs/origin
fi
[[ $(<logs/origin) == "$1" && $(git -C src rev-parse HEAD) == "$pin" ]]
# Reapply only our hooks on a rerun; never reset unknown source edits.
if [[ -e logs/patch ]]; then git -C src apply -R /lab/logs/patch; fi
rm -f src/include/basalt/core/ista_capture.hpp
[[ -z $(git -C src status --porcelain) ]]
git -C src apply /probe/capture.patch
cp /probe/capture.patch logs/patch
cp /probe/ista_capture.hpp src/include/basalt/core/
git -C src diff --check
git -C src status --porcelain
TIMEFORMAT='Build wall %3R s; user %3U s; sys %3S s'
time cmake --build /lab/build --parallel 2 --target basalt basalt-vision
if grep -aq BASALT_ISTA_TRACE_DIR stage/bin/basalt; then exit 1; fi
grep -aq BASALT_ISTA_CAPTURE_DIR stage/bin/basalt
sha256sum /probe/{capture.patch,ista_capture.hpp} stage/bin/{basalt,basalt-vision} | tee logs/build.sha256
[[ -z $(git -C /pin status --porcelain) ]]
