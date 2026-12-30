#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
mkdir -p .scratch/T098
export TMPDIR="$PWD/.scratch/T098" OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=3 BLIS_NUM_THREADS=3 MKL_NUM_THREADS=3
exec nice -n 10 taskset -c 2,3,4 python3 -IB probes/ista_real_fidelity/run.py
