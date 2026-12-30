#!/usr/bin/bash
# From lab root: taskset -c 0,1 bash probes/down_launch/offline.sh
# Never run a linked vendor ELF, physical mode, mount or JIT here.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin LC_ALL=C
lab=$PWD
out=$lab/.scratch/T140
[[ $(realpath -m "$out") == "$out" && ! -e $out/launch.sha256 && ! -L $out/launch.sha256 && ! -e $out/case-inputs.sha256 && ! -L $out/case-inputs.sha256 ]]
mkdir -p "$out"
export TMPDIR=$out
src=$lab/probes/down_launch
cd "$out"
python3 -IBS "$src/build.py" >build.log 2>&1
{
    bash -n "$lab/scripts/run_down_reuse.sh"
    bash -n "$lab/scripts/check_down_reuse_mount.sh"
    for f in "$src/test.cpp" "$lab/probes/expert_bench/test.cpp" "$lab/probes/down_handoff/test.cpp" "$lab/probes/down_reuse/test.cpp"; do
        executable=$(basename "$(dirname "$f")")-test
        g++ -std=c++20 -O2 -Wall -Wextra -Werror "$f" -o "$executable"
        ./"$executable"
    done
    sha256sum -c ../T121/fixture.sha256
    python3 -IBS "$lab/scripts/down_reuse_test.py"
    python3 -IBS "$lab/scripts/gate_m8_reviewed.py" replay
} >tests.log 2>&1
python3 -IBS "$lab/scripts/down_reuse_seal.py" >seal.log
seal=$(sha256sum launch.sha256); seal=${seal%% *}
bash -p "$lab/scripts/run_down_reuse.sh" --verify-manifest-only "$seal" >verify.log
if bash -p "$lab/scripts/run_down_reuse.sh" --verify-manifest-only "$(printf '%064d' 0)" >wrong-seal.log 2>&1; then exit 1; fi
printf 'seal %s verified, wrong digest rejected\n' "$seal"
