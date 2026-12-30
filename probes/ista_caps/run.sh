#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
out="$PWD/.scratch/T135"
probe=probes/ista_caps
mkdir -p "$out"
export TMPDIR="$out"
python3 -IBS "$probe/extract.py"
patch --batch --fuzz=0 -o "$out/capped.inc" "$out/stock.inc" < "$probe/caps.patch"
g++ -std=c++17 -O1 -Wall -Wextra -Werror -D_GLIBCXX_ASSERTIONS -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$out/include" -I"$out" "$probe/native.cpp" -o "$out/native"
"$out/native" | tee "$out/results.txt"
