#!/bin/bash
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 6291456
[[ $PWD == /lab && $HOME == /lab/home && ! -e /sys && ! -e /dev/nvidia0 && ! -e /dev/tenstorrent ]]
for path in / /probe /usr /opt/cuda /dev /proc; do
    [[ $(findmnt -nr -o VFS-OPTIONS -T "$path") =~ (^|,)ro(,|$) ]]
done
[[ $(wc -l </proc/net/route) == 1 ]]
[[ $(git -C /src rev-parse HEAD) == b9761d8d944888a0b8de5b568f7e4b24e1f1580d && -z $(git -C /src status --porcelain) ]]
grep -qx 'PEER_ADA:BOOL=OFF' build/CMakeCache.txt
grep -qx 'PEER_AMPERE:BOOL=OFF' build/CMakeCache.txt
grep -q '^CMAKE_CUDA_ARCHITECTURES:.*=120$' build/CMakeCache.txt
echo 'ca5691f527334231fd212adbbe13475a7aec20068603308b499725e2a6c784f6  /down32.hpp' | sha256sum -c -
python3 -IBS /probe/prepare.py
git -C /src diff --check
git -C /src diff > logs/overlay.patch
[[ $(git -C /src diff --name-only) == $'src/kernels/cpu/iq_avx512.cpp\nsrc/kernels/cpu/pool_native.cpp' ]]
cmake --build /lab/build --parallel 2 --target basalt
for part in iq_avx512 pool_native; do
    obj=build/CMakeFiles/kernels_cpu.dir/src/kernels/cpu/$part.cpp.o
    [[ $obj -nt /src/src/kernels/cpu/$part.cpp ]]
done
grep -aq LAB259_IQ1S_DOWN bin/basalt
sha256sum /probe/{impl.hpp,switch.hpp,prepare.py,build.sh,inside.sh} /down32.hpp logs/overlay.patch bin/basalt > logs/build.sha256
readelf -d bin/basalt > logs/dynamic
printf 'verified private link only\n'
