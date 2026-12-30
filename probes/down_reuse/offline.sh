#!/bin/bash
# Invoke with taskset -c 0,1 bash probes/down_reuse/offline.sh from lab root.
set -euo pipefail
src=$PWD/probes/down_reuse
export TMPDIR=$PWD/.scratch/T121
mkdir -p "$TMPDIR"
cd "$TMPDIR"
g++ -std=c++20 -O2 -Wall -Wextra -Werror "$src/test.cpp" -o cpu
./cpu | tee cpu.log
sha256sum hidden.bf16 down.bfp8 oracle.bf16 | tee fixture.sha256
python -B "$src/build.py" >build.log 2>&1
grep '^PASS' build.log
