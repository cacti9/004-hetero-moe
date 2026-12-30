#!/bin/bash
set -euo pipefail
umask 077
ulimit -c 0
ulimit -v 2500000
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
src=probes/ista_provider_adapter
out=.scratch/T173
mkdir -p "$out"
nice -n 10 python3 -IBS "$src/fixture.py" > "$out/fixture.hpp"
nice -n 10 g++ -std=c++20 -Wall -Wextra -Werror -O2 -ffp-contract=off -fsanitize=undefined -fno-sanitize-recover=all \
  -I"$out" -Iprobes/ista_override_engine "$src/adapter.cpp" -lcrypto -o "$out/check"
nice -n 10 "$out/check" > "$out/result.txt"
