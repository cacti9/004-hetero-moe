#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
ulimit -v 3145728
p=probes/ista_down32_replay
d=.scratch/T258
src=.scratch/T003/basalt
[[ $# == 1 && $1 =~ ^[a-zA-Z0-9_]+\.h(pp)?$ && -f probes/ista_down32/$1 ]]
mkdir -p "$d"
export TMPDIR="$PWD/$d" OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 BLIS_NUM_THREADS=1
nice -n 10 taskset -c 0,1 g++ -std=c++20 -O3 -DNDEBUG -mavx512f -mavx512bw -mavx512vl -mavx512dq -mavx512vnni -mavx512vbmi -mf16c -mfma -mbmi2 \
  -I"$src/include" -Iprobes/ista_down32 "-DDOWN_HEADER=\"$1\"" -shared -fPIC -Wl,-z,defs "$p/native.cpp" "$src/src/kernels/cpu/iq_avx512.cpp" -o "$d/native.so"
sha256sum "$p"/{replay.py,native.cpp,offline.sh} "probes/ista_down32/$1" "$src/src/kernels/cpu/iq_avx512.cpp" "$d/native.so" > "$d/sources.sha256"
nice -n 10 taskset -c 0,1 python3 -IB "$p/replay.py" | tee "$d/aggregate.json"
