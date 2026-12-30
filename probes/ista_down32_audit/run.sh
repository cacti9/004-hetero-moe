#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
ulimit -v 900000
mkdir -p .scratch/T260
export TMPDIR="$PWD/.scratch/T260" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
nice -n 10 taskset -c 0 g++ -std=c++20 -O3 -DNDEBUG -mavx512f -mavx512bw -mavx512vl -mavx512dq -mavx512vnni -mavx512vbmi -mf16c -mfma -mbmi2 -I.scratch/T003/basalt/include -Iprobes/ista_down32 probes/ista_down32_audit/audit.cpp -o .scratch/T260/audit
nice -n 10 taskset -c 0 .scratch/T260/audit | tee .scratch/T260/result.txt
sha256sum probes/ista_down32/down32.hpp probes/ista_down32_audit/{audit.cpp,run.sh} .scratch/T003/basalt/include/basalt/ggml/ggml_common.h .scratch/T260/audit > .scratch/T260/sha256.txt
