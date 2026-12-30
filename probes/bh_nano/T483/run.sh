#!/bin/bash
# Run from clean T483 with no bank or banks.sha256. Do not overwrite existing outputs.
set -euo pipefail
cd "$(dirname "$0")"
[[ ! -e $HOME/p150-nano-bank && ! -e banks.sha256 ]]
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
D=../T368/bh-gsq-tp4/src
ionice -c3 nice g++ -std=c++20 -O3 -fPIC -shared -I$D codec.cpp $D/bh_gsq_quant.cpp -o codec.so
sha256sum -c frozen.sha256
ionice -c3 nice python -Bu -c 'import gate,resource; ok=gate.gate();print("peak RSS KiB",resource.getrusage(0).ru_maxrss);exit(int(not ok))' 2>&1 | tee gate.log
ionice -c3 nice python -Bu build.py >build.log 2>&1
ionice -c3 nice python -Bu verify.py 2>&1 | tee verify.log
