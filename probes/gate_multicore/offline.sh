#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p .scratch/T023
export HOME="$PWD/.scratch/T023" TMPDIR="$PWD/.scratch/T023" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
g++ -std=c++17 -O2 -Wall -Wextra -Werror probes/gate_multicore/host.cpp -o .scratch/T023/host
{ .scratch/T023/host 8 9; ! .scratch/T023/host 8 8; ! .scratch/T023/host 0 72; ! .scratch/T023/host 8x 9; } > .scratch/T023/host.log 2>&1
python probes/gate_multicore/offline.py > .scratch/T023/offline.log 2>&1
