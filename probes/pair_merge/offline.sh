#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
export TMPDIR=$PWD/.scratch/T122 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
mkdir -p "$TMPDIR"
ulimit -c 0
taskset -c 2 g++ -O2 -std=c++20 -Wall -Wextra -Werror -ffp-contract=off -fPIC -shared probes/pair_merge/test.cpp -o "$TMPDIR/test.so"
taskset -c 2 python3 -IB probes/pair_merge/check.py > "$TMPDIR/check.log"
taskset -c 2 python3 -IBS probes/pair_merge/cross.py > "$TMPDIR/build.log" 2>&1
readelf -h "$TMPDIR/obj/brisck.o" > "$TMPDIR/object.log"
size "$TMPDIR/obj/brisck.o" >> "$TMPDIR/object.log"
nm -u "$TMPDIR/obj/brisck.o" >> "$TMPDIR/object.log"
