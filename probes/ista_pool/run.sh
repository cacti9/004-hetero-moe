#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p .scratch/T278
c++ -std=c++20 -O2 -I.scratch/T003/basalt/include -I.scratch/T041/build/generated \
  probes/ista_pool/smoke.cpp -Wl,--start-group \
  .scratch/T041/build/libkernels_cpu.a .scratch/T041/build/libggml_quants.a \
  .scratch/T041/build/libplatform.a -Wl,--end-group -pthread -ldl -o .scratch/T278/smoke
exec systemd-run --user --wait --pipe --collect -p MemoryMax=2G -p MemorySwapMax=0 \
  -p LimitCORE=0 -p RuntimeMaxSec=120 -p Nice=10 "$PWD/.scratch/T278/smoke"
