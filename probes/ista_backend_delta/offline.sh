#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
ulimit -v 3145728
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p .scratch/T243
chmod 700 .scratch/T243
nice -n 10 taskset -c 0,1 python3 -IB probes/ista_backend_delta/test.py
nice -n 10 taskset -c 0,1 python3 -IB probes/ista_backend_delta/run.py > .scratch/T243/aggregate.json
