#!/usr/bin/env bash
set -eu
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
d=.scratch/T096
mkdir -p "$d"
export TMPDIR="$PWD/$d" OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 BLIS_NUM_THREADS=1
src=.scratch/T003/basalt
p=probes/ista_alignment
case ${1:-} in
  build)
    g++ -std=c++20 -O3 -DNDEBUG -mavx512f -mavx512bw -mavx512vl -mavx512dq -mavx512vnni -mavx512vbmi -mf16c -mfma -mbmi2 \
      -I"$src/include" -shared -fPIC -Wl,-z,defs "$p/replay.cpp" "$src/src/kernels/cpu/iq_avx512.cpp" -o "$d/replay.so" ;;
  test) exec python3 -IB "$p/test.py" ;;
  check) [ "$#" = 2 ] && exec python3 -IB "$p/check.py" "$2" || exit 2 ;;
  *) echo 'usage: offline.sh build | test | check /absolute/private/ista-anchors-v1.bin' >&2; exit 2 ;;
esac
