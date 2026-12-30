#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
lab=$(realpath -e "$(dirname "$0")/../..")
out="$lab/.scratch/T074"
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
    python3 -IBS "$lab/probes/expert_m8/build.py" > build.log 2>&1
    rc=0; ./expert_m8_offline 1 "$lab/.scratch/full-expert" "$lab/probes/expert_host/kernels" "$lab/probes/expert_m8/kernels" 11x10 --physical-authorized > refusal.log 2>&1 || rc=$?
    [[ $rc == 2 ]]; grep -Fxq "physical execution disabled in offline build" refusal.log
    ! grep -q "begin physical discovery" refusal.log
    nm -C ./expert_m8_physical > physical-symbols.log
    grep -q "expert::Backend::submit" physical-symbols.log
    for f in "$lab/scripts/run_expert_m8.sh" "$lab/scripts/check_expert_m8_mount.sh"; do bash -n "$f"; done
    ./expert_m8_offline --offline-check "$lab/.scratch/full-expert" > oracle.log 2>&1
    g++ -std=c++20 -O2 -Wall -Wextra -Werror -Wno-missing-field-initializers -pthread "$lab/probes/expert_m8/protocol_test.cpp" -o protocol-test > protocol.log 2>&1
    timeout --kill-after=1s 20s ./protocol-test >> protocol.log 2>&1
    python3 -IBS "$lab/probes/expert_m8/cross_compile.py" > cross-compile.log 2>&1
    find kernel_objects -type f -name "*.o" -print0 | sort -z | xargs -0 readelf -h > objects.log
    [[ $(grep -c "Machine:.*RISC-V" objects.log) == 10 && $(grep -c "Type:.*REL" objects.log) == 10 ]]
    python3 -IBS "$lab/scripts/gate_m8_reviewed.py" replay > reviewed-replay.log 2>&1
    python3 -IBS "$lab/scripts/test_expert_m8_launch.py" > parser-tests.log 2>&1
    g++ -std=c++20 -Wall -Wextra -Werror "$lab/probes/expert_bench/test.cpp" -o lifecycle-test > lifecycle-test.log 2>&1
    ./lifecycle-test >> lifecycle-test.log 2>&1
    printf "Inherited run_session fault-injection tests passed\n" >> lifecycle-test.log
    python3 -IBS "$lab/scripts/seal_expert_m8.py" > seal.log 2>&1
    read -r seal _ < <(sha256sum launch.sha256)
    bash -p "$lab/scripts/run_expert_m8.sh" --verify-manifest-only "$seal" > verify.log 2>&1
    if bash -p "$lab/scripts/run_expert_m8.sh" --verify-manifest-only "$(printf %064d 0)" > wrong-seal.log 2>&1; then exit 1; fi
  ' _ "$lab" "$out"
