#!/usr/bin/env bash
# C007 T017/A001: one reserved P150a invocation per K, shorter first; no retries.
set -Eeuo pipefail
export PATH=/usr/bin:/bin
umask 077
ulimit -c 0
[[ $# == 1 && ( $1 == --mount-check || $1 == --authorized-once ) ]] || exit 2
mode=$1
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
cd "$lab"
out="$lab/.scratch/T017"
prior="$lab/.scratch/T015"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
node=/dev/tenstorrent/0
cls='/sys/class/tenstorrent/tenstorrent!0'
asic=/dev/tenstorrent/by-id/blackhole-8FB73AF33254E512
bdf=0000:19:00.0
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe)
[[ $(realpath -e "$out") == "$out" && ! -L "$out" ]]
verify() {
    sha256sum -c "$out/authorized.sha256"
    [[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
}
check_target() {
    [[ -c "$node" && $(basename "$(realpath -e "$cls/device")") == "$bdf" && $(realpath -e "$asic") == "$node" ]]
    [[ $(<"$cls/dev") == "$(stat -c '%Hr:%Lr' "$node")" ]]
}
prepare_mounts() {
    local lock placeholder
    check_target
    node_id=$(stat -c '%d:%i:%t:%T' "$node")
    mounts=(--ro-bind "$placeholders" /dev/shm)
    ids=()
    for lock in "${locks[@]}"; do
        [[ -f "$lock" && ! -L "$lock" && -w "$lock" ]]
        placeholder="$placeholders/${lock##*/}"
        [[ -f "$placeholder" && ! -s "$placeholder" && ! -L "$placeholder" ]]
        mounts+=(--bind "$lock" "$lock")
        ids+=("$(stat -c '%d:%i' "$lock")")
    done
}
make_sandbox() {
    local run=$1; shift
    sandbox=(bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev
        --dev-bind "$node" "$node" "${mounts[@]}" --bind "$run" "$run" --bind "$run/tmp" /tmp
        --chdir "$run" --clearenv --setenv PATH "$PATH"
        --setenv HOME "$run/home" --setenv TMPDIR "$run/tmp" --setenv XDG_CACHE_HOME "$run/cache"
        --setenv XDG_CONFIG_HOME "$run/config" --setenv XDG_DATA_HOME "$run/data" --setenv XDG_STATE_HOME "$run/state"
        --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_HOME "$run" --setenv TT_METAL_CACHE "$run/cache/tt-metal"
        --setenv TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES 0 --setenv TT_VISIBLE_DEVICES "$bdf"
        --setenv CUDA_VISIBLE_DEVICES '' bash "$lab/scripts/check_bfp2_mount_t017.sh"
        "$node_id" "$(stat -c '%d:%i' "$run/tmp")" "$lab/.scratch/T010/tmpfile-host-repro.py" "${ids[@]}" "$@")
}
show_command() { printf 'command:'; printf ' %q' "$@"; printf '\n'; }
new_run() { mkdir "$1"; mkdir "$1"/{home,tmp,cache,config,data,state}; }
placeholders="$out/lock-mountpoints"
if [[ $mode == --mount-check ]]; then
    verify
    [[ ! -e "$out/authorized-sequence" && ! -L "$out/authorized-sequence" ]]
    mkdir -p "$placeholders"
    [[ $(realpath -e "$placeholders") == "$placeholders" ]]
    for lock in "${locks[@]}"; do
        placeholder="$placeholders/${lock##*/}"
        if [[ ! -e "$placeholder" ]]; then (set -o noclobber; : > "$placeholder"); fi
    done
    run=$(mktemp -d "$out/mount-test.XXXXXXXX")
    mkdir "$run"/{home,tmp,cache,config,data,state}
    prepare_mounts
    make_sandbox "$run"
    show_command "${sandbox[@]}"
    "${sandbox[@]}"
    set -o noclobber
    printf 'validated mount namespace (no accelerator open)\n' > "$out/mount-check.passed"
    exit
fi
[[ -f "$out/mount-check.passed" && ! -L "$out/mount-check.passed" ]]
[[ $(realpath -e "$placeholders") == "$placeholders" ]]
# Atomic claim, kept even if the first preflight aborts.
campaign="$out/authorized-sequence"
mkdir "$campaign"
exec > "$campaign/sequence.log" 2>&1
trap 'rc=$?; printf "STOP status=%d line=%s time=%s\n" "$rc" "$LINENO" "$(date --iso-8601=ns)" >&2' ERR
printf 'C007 T017/A001 P150a-only start %s\n' "$(date --iso-8601=ns)"
# Start after the last known-clean T011 close; a fresh journal query is also required post-run.
since='2026-12-24 18:51:44 +0900'
fault_pattern='19:00\.0|tenstorrent|AER:|IOMMU.*fault|PCIe Bus Error'
no_matches() {
    local rc=0
    grep -Ei -- "$1" "$2" || rc=$?
    [[ $rc == 1 ]]
}
lock_and_holder_check() {
    local run=$1 phase=$2 rc=0 i
    check_target
    [[ $(stat -c '%d:%i:%t:%T' "$node") == "$node_id" ]]
    for i in "${!locks[@]}"; do
        [[ ! -L ${locks[i]} && $(stat -c '%d:%i' "${locks[i]}") == "${ids[i]}" ]]
    done
    printf 'target=%s BDF=%s ASIC=8FB73AF33254E512 AI_MHz=%s\n' "$node" "$bdf" "$(<"$cls/tt_aiclk")"
    [[ $(<"$cls/tt_aiclk") == 800 ]]
    fuser -v "$node" "${locks[@]}" > "$run/fuser-$phase.log" 2>&1 || rc=$?
    printf '%s fuser_exit=%d\n' "$phase" "$rc"
    [[ $rc == 1 && ! -s "$run/fuser-$phase.log" ]]
    lslocks -n -o PID,COMMAND,PATH > "$run/lslocks-$phase.log"
    no_matches 'tenstorrent/0|TT_UMD_LOCK\..*_0_PCIe|tt-drisc-seats' "$run/lslocks-$phase.log"
}
preflight() {
    local run=$1
    date --iso-8601=ns
    lock_and_holder_check "$run" preflight
    ps -eo pid=,comm=,args= | awk -v self="$$" '
        $1 != self && ($2 ~ /^bfp2_(matmul|reduce|long|long_physi)$/ ||
         ($2 == "bash" && $0 ~ /(run_bfp2_t017\.sh|run_t010\.sh|run_authorized\.sh) --authorized[^ ]*$/)) {print}
    ' > "$run/overlap-preflight.log"
    [[ ! -s "$run/overlap-preflight.log" ]]
    loginctl list-sessions --no-legend
    journalctl -k -b -n 1 --no-pager -o json > "$run/journal-available.log" 2>&1
    grep -q '"_TRANSPORT":"kernel"' "$run/journal-available.log"
    journalctl -k --since "$since" --no-pager > "$run/kernel-preflight.log" 2>&1
    no_matches "$fault_pattern" "$run/kernel-preflight.log"
    echo 'Fresh preflight passed'
}
pass_log() {
    awk '
        BEGIN {
            record[1]="RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0"; record[2]="unit mesh open returned";
            record[3]="begin BF16 control"; record[4]="BF16 control mismatches=0 max_abs=0";
            record[5]="begin BFP2_B"; record[6]="BFP2_B mismatches=0 max_abs=0";
            record[7]="queues drained; closing mesh"; record[8]="explicit mesh close returned 1";
            record[9]="mesh wrapper released; awaiting process exit"
        }
        {for (i=1; i<=9; i++) if ($0==record[i] && i!=++found) exit 1}
        END {if (found!=9) exit 1}
    ' "$1"
    grep -Eq '^descriptor=.* logical=0 BDF=0000:19:00\.0$' "$1"
    grep -Fq 'Opening local chip ids/PCIe ids: {0}/[0] and remote chip ids {}' "$1"
    grep -Fq 'Closing devices in cluster completed.' "$1"
    grep -Fq 'Cluster destructor completed.' "$1"
    # Known T011 informational warnings are allowed; unexpected warnings/errors stop progression.
    awk '/\| (warning|error|critical|fatal) +\|/ && !/using regular pages; pre-allocate hugepages|Unknown motherboard .*falling back to bus_id as tray_id|No Physical Grouping Descriptor file found/ {print; bad=1} END {exit bad}' "$1"
}
for k in 2304 5120; do
    run="$campaign/k$k"
    new_run "$run"
    verify
    prepare_mounts
    d="$prior/k$k"
    make_sandbox "$run" "$out/bfp2_long_physical" "$k" "$d/activation.bf16" "$d/weights.bfp2" \
        "$d/control.bf16" "$d/expected.bf16" "$lab/probes/bfp2_long/kernels" --physical-authorized
    cmd=(timeout --verbose --signal=TERM --kill-after=5s 115s "${sandbox[@]}")
    show_command "${cmd[@]}"
    preflight "$run"
    printf 'K=%s launch=%s\n' "$k" "$(date --iso-8601=ns)"
    status=0; "${cmd[@]}" > "$run/device.log" 2>&1 || status=$?
    printf 'K=%s bounded_device_exit=%d at=%s\n' "$k" "$status" "$(date --iso-8601=ns)"
    # Capture the kernel journal even when the bounded run fails. No device access here.
    journalctl -k --since "$since" --no-pager > "$run/kernel-postflight.log" 2>&1
    no_matches "$fault_pattern" "$run/kernel-postflight.log"
    [[ $status == 0 ]]
    pass_log "$run/device.log"
    lock_and_holder_check "$run" postflight
    printf 'K=%s pass and clean close/postflight at=%s\n' "$k" "$(date --iso-8601=ns)"
done
echo 'T017 sequence passed'
