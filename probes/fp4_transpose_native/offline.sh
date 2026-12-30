#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
out=$PWD/.scratch/T188
[[ $(realpath -m "$out") == "$out" ]]
mkdir -p "$out"
[[ -O $out && $(stat -c %a "$out") == 700 && ! -e $out/launch.sha256 && ! -e $out/case-inputs.sha256 && ! -e $out/build.log ]]
export TMPDIR=$out OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
p=probes/fp4_transpose_native
python3 -IBS "$p/build.py" > "$out/build.log" 2>&1
nm -C "$out/link-only" > "$out/symbols.log"
for sym in 'expert::Backend::submit()' 'expert::Backend::build()' 'expert::worker(' 'expert::gated_chip()'; do
    grep -Fq "$sym" "$out/symbols.log"
done
readelf -d "$out/link-only" > "$out/dynamic.log"
sha256sum "$p"/*.{py,sh,cpp,hpp} "$p"/kernels/* probes/expert_host/lifecycle.hpp .scratch/T188/{pins.inc,link-only} > "$out/local.sha256"
