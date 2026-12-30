#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ $# == 2 && $1 == --test ]]; then mode=--test; root=$2
elif [[ $# == 3 && $1 == --full ]]; then mode=--full; shapes=$(realpath "$2"); root=$3
else echo 'usage: run.sh --test NEW_OUTPUTDIR | --full shapes.txt NEW_OUTPUTDIR' >&2; exit 2; fi
mkdir -p .scratch/T288
c++ -std=c++20 -O2 -I.scratch/T003/basalt/include -I.scratch/T041/build/generated probes/ista_pool_mixed/timer.cpp -Wl,--start-group .scratch/T041/build/libkernels_cpu.a .scratch/T041/build/libggml_quants.a .scratch/T041/build/libplatform.a -Wl,--end-group -pthread -ldl -o .scratch/T288/timer
mkdir "$root"; root=$(realpath "$root")
args=("$PWD/.scratch/T288/timer" "$mode")
[[ $mode == --test ]] || args+=("$shapes")
args+=("$root")
systemd-run --user --wait --pipe --collect -p MemoryMax=2G -p MemorySwapMax=0 -p LimitCORE=0 -p RuntimeMaxSec=180 -p Nice=10 taskset -c 0-15 "${args[@]}"
