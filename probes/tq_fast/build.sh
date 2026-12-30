#!/bin/bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../.."
out=.scratch/T064
mkdir -p "$out"
export TMPDIR="$PWD/$out"
sfpi=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal/runtime/sfpi/compiler/bin/riscv-tt-elf
"$sfpi-g++" --version > "$out/compiler.txt"
for s in 0 1; do
  for t in 0 1; do
    f=$out/s${s}t${t}
    "$sfpi-g++" -mcpu=tt-bh -O3 -Wall -Wextra -Werror -std=c++17 -fno-exceptions -fno-rtti -ffreestanding -DSHIFTED=$s -DTAGGED=$t -c probes/tq_fast/object.cpp -o "$f.o"
    "$sfpi-objdump" -drC "$f.o" > "$f.asm"
    "$sfpi-size" -A "$f.o" > "$f.size"
  done
done
python3 -B probes/tq_fast/count.py | tee "$out/counts.txt"
g++ -O3 -Wall -Wextra -Werror -std=c++17 probes/tq_fast/test.cpp probes/ista_qb2/expand.cpp -o "$out/test"
"$out/test" | tee "$out/test.txt"
