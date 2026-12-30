#!/bin/bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../.."
out=.scratch/T093
mkdir -p "$out"
export TMPDIR="$PWD/$out" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
sfpi=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal/runtime/sfpi/compiler/bin/riscv-tt-elf
flags=(-O3 -Wall -Wextra -Werror -std=c++17 -fno-exceptions -fno-rtti probes/iq_native/slab.cpp)
g++ "${flags[@]}" -fPIC -shared -o "$out/slab.so"
if [[ -x $sfpi-g++ ]]; then
    "$sfpi-g++" --version > "$out/compiler.txt"
    "$sfpi-g++" -mcpu=tt-bh -ffreestanding -fstack-usage "${flags[@]}" -c -o "$out/slab.o"
    "$sfpi-objdump" -drC "$out/slab.o" > "$out/slab.asm"
    "$sfpi-size" -A "$out/slab.o" > "$out/slab.size"
    python3 -B probes/iq_native/count.py | tee "$out/counts.txt"
fi
python3 -B probes/iq_native/check.py "$@" | tee "$out/results.json"
