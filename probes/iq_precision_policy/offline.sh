#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
mkdir -p .scratch/T123
export TMPDIR="$PWD/.scratch/T123" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=2 BLIS_NUM_THREADS=2 MKL_NUM_THREADS=2
exec nice -n 10 taskset -c 2,3 python3 -IB probes/iq_precision_policy/policy.py "${1:-test}"
