#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
out="$PWD/.scratch/T141"
probe=probes/ista_plan_caps
mkdir -p "$out"
export TMPDIR="$out"
python3 -IBS "$probe/extract.py"
patch --batch --fuzz=0 -o "$out/capped.inc" "$out/stock.inc" < probes/ista_caps/caps.patch
g++ -std=c++17 -O1 -Wall -Wextra -Werror -D_GLIBCXX_ASSERTIONS -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$out/include" -I"$out" -Iprobes/ista_caps "$probe/plan.cpp" -o "$out/plan"
(cd "$out" && ./plan) > "$out/results.txt"
python3 -IBS "$probe/reconcile.py" | tee "$out/comparison.txt"
