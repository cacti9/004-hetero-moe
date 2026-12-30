#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
export OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 OMP_NUM_THREADS=1 BLIS_NUM_THREADS=2
exec nice -n 10 taskset -c 2,3 python3 -IB probes/fp4_anchors/anchors.py
