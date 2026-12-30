#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
mkdir -p .scratch/T107
export TMPDIR="$PWD/.scratch/T107" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=3 BLIS_NUM_THREADS=3 MKL_NUM_THREADS=3
if [[ ${1:-} != inner ]]; then exec nice -n 10 taskset -c 2,3,4 bash probes/iq_factor_fidelity/offline.sh inner "${1:-test}"; fi
g++ -std=c++20 -march=native -O3 -ffp-contract=off -fPIC -shared -Wl,-z,defs -I.scratch/T003/basalt/include probes/iq_factor_fidelity/factor.cpp -o .scratch/T107/factor.so
exec python3 -IB probes/iq_factor_fidelity/screen_factor.py "$2"
