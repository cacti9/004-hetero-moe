#!/bin/bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../.."
out=.scratch/T139
mkdir -p "$out"
export TMPDIR="$PWD/$out" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
src=probes/fp4_expand
flags=(-O3 -Wall -Wextra -Werror -std=c++17 -fno-rtti -fno-exceptions "$src/expand.cpp")
/usr/bin/clang++ --version > "$out/compiler.txt"
/usr/bin/clang++ "${flags[@]}" -shared -fPIC -o "$out/expand.so"
for fn in BFP BF DIRECT; do
    /usr/bin/clang++ "${flags[@]}" --target=riscv32 -march=rv32im_zba_zbb -mabi=ilp32 -mno-relax -ffreestanding -fstack-usage -D${fn}_ONLY -c -o "$out/$fn.o"
    /usr/bin/llvm-objdump -dr "$out/$fn.o" > "$out/$fn.asm"
done
python3 -IB "$src/count.py" | tee "$out/counts.txt"
python3 -IB "$src/check.py" "$@" | tee "$out/results.json"
