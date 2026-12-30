#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
lab=$(realpath -e "$(dirname "$0")/../..")
out="$lab/.scratch/T069"
[[ $(realpath -e "$lab/.scratch") == "$lab/.scratch" && ! -L $out ]]
mkdir -p "$out"
[[ ! -e "$out/launch.sha256" && ! -L "$out/launch.sha256" ]]
for d in tmp home; do [[ ! -L "$out/$d" ]]; mkdir -p "$out/$d"; done
exec bwrap --die-with-parent --unshare-user --unshare-net --unshare-pid --unshare-ipc --cap-drop ALL \
  --ro-bind / / --dev /dev --proc /proc --bind "$out" "$out" --bind "$out/tmp" /tmp \
  --clearenv --setenv PATH /usr/bin:/bin --setenv LC_ALL C --setenv HOME "$out/home" --setenv TMPDIR /tmp \
  --chdir "$out" /usr/bin/bash -euc '
    lab=$1 out=$2
    [[ ! -e /dev/tenstorrent && ! -e /dev/nvidiactl && ! -e /dev/dri && ! -e /dev/kfd ]]
    python3 -IBS "$lab/probes/gate_overlap/build.py" > build.log 2>&1
    rc=0; ./gate_overlap_offline k512 1 "$lab/.scratch/T022" "$lab/probes/gate_overlap/kernels" 11x10 --physical-authorized > refusal.log 2>&1 || rc=$?
    [[ $rc == 2 ]]; grep -Fxq "physical execution disabled in offline build" refusal.log
    ! grep -q "begin physical discovery" refusal.log
    nm -C ./gate_overlap_physical > physical-symbols.log
    grep -q "gate_m8::Backend::submit" physical-symbols.log
    for f in "$lab/scripts/run_gate_overlap.sh" "$lab/scripts/check_gate_overlap_mount.sh"; do bash -n "$f"; done
    ./gate_overlap_offline --offline-check "$lab/.scratch/T022" > oracle.log 2>&1
    g++ -std=c++20 -O2 -Wall -Wextra -Werror -Wno-missing-field-initializers -pthread "$lab/probes/gate_overlap/protocol_test.cpp" -o protocol-test > protocol.log 2>&1
    timeout --kill-after=1s 20s ./protocol-test >> protocol.log 2>&1
    python3 -IBS "$lab/probes/gate_overlap/cross_compile.py" > cross-compile.log 2>&1
    find kernel_objects -type f -name "*.o" -print0 | sort -z | xargs -0 readelf -h > objects.log
    [[ $(grep -c "Machine:.*RISC-V" objects.log) == 22 && $(grep -c "Type:.*REL" objects.log) == 22 ]]
    python3 -IBS "$lab/scripts/gate_m8_reviewed.py" replay > reviewed-replay.log 2>&1
    python3 -IBS "$lab/scripts/test_gate_overlap_launch.py" > parser-tests.log 2>&1
    g++ -std=c++20 -Wall -Wextra -Werror "$lab/probes/expert_bench/test.cpp" -o lifecycle-test > lifecycle-test.log 2>&1
    ./lifecycle-test >> lifecycle-test.log 2>&1
    printf "Inherited run_session fault-injection tests passed\n" >> lifecycle-test.log
    python3 -IBS "$lab/scripts/seal_gate_overlap.py" > seal.log 2>&1
  ' _ "$lab" "$out"
