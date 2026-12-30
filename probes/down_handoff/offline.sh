#!/bin/bash
# From lab root: taskset -c 0,1 bash probes/down_handoff/offline.sh
set -euo pipefail
src=$PWD/probes/down_handoff
export TMPDIR=$PWD/.scratch/T136
mkdir -p "$TMPDIR"
cd "$TMPDIR"
for probe in down_reuse down_handoff; do
    g++ -std=c++20 -O2 -Wall -Wextra -Werror "$src/../$probe/test.cpp" -o "$probe-test"
    ./"$probe-test" | tee "$probe.log"
done
sha256sum -c ../T121/fixture.sha256
python -B "$src/build.py" >build.log 2>&1
grep '^PASS' build.log
