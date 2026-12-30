#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
export TMPDIR="$PWD/.scratch/T134"
[[ $(realpath -e .scratch) == "$PWD/.scratch" && ! -L $TMPDIR ]]
mkdir -p "$TMPDIR"
# Sequential; the linked factory is never loaded/executed.
taskset -c 2 g++ -std=c++20 -O3 -ffp-contract=off -Wall -Wextra -Werror probes/pair_stock/test.cpp -o "$TMPDIR/test"
taskset -c 2 "$TMPDIR/test" > "$TMPDIR/check.log"
taskset -c 2,3 python3 -IBS probes/pair_stock/build.py > "$TMPDIR/build.log" 2>&1
nm -DC "$TMPDIR/factory.so" > "$TMPDIR/symbols.log"
grep -q ' T full_expert::build_matched(' "$TMPDIR/symbols.log"
if grep -E 'Enqueue|OpenMesh|CreateDevice|CloseDevice' "$TMPDIR/symbols.log"; then exit 1; fi
readelf -h "$TMPDIR"/obj/*/*.o > "$TMPDIR/objects.log"
[[ $(grep -c 'Machine:.*RISC-V' "$TMPDIR/objects.log") == 13 && $(grep -c 'Type:.*REL' "$TMPDIR/objects.log") == 13 ]]
