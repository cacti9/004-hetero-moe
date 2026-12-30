#!/usr/bin/env bash
# T011: one K32 invocation then at most one K64 invocation; no retries.
set -euo pipefail
export PATH=/usr/bin:/bin
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/../..")
cd "$lab"
out="$lab/.scratch/T011"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
node=/dev/tenstorrent/0
cls='/sys/class/tenstorrent/tenstorrent!0'
asic=/dev/tenstorrent/by-id/blackhole-8FB73AF33254E512
bdf=0000:19:00.0
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe)
[[ $# == 1 && ( $1 == --mount-check || $1 == --authorized-once ) ]] || exit 2
[[ $(realpath -e "$out") == "$out" && ! -L "$out" ]]
sha256sum -c .scratch/T011/authorized.sha256
ulimit -c 0
placeholders="$out/lock-mountpoints"
mkdir -p "$placeholders"
[[ $(realpath -e "$placeholders") == "$placeholders" ]]
mounts=(--ro-bind "$placeholders" /dev/shm)
ids=()
for lock in "${locks[@]}"; do
    [[ -f "$lock" && ! -L "$lock" && -w "$lock" ]]
    placeholder="$placeholders/${lock##*/}"
    [[ ! -L "$placeholder" ]]
    if [[ ! -e "$placeholder" ]]; then (set -o noclobber; : > "$placeholder"); fi
    [[ -f "$placeholder" && ! -s "$placeholder" ]]
    mounts+=(--bind "$lock" "$lock")
    ids+=("$(stat -c '%d:%i' "$lock")")
done
if [[ $1 == --mount-check ]]; then
    bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev \
        --dev-bind "$node" "$node" "${mounts[@]}" --bind "$out/tmp" /tmp \
        --clearenv --setenv PATH "$PATH" --setenv TMPDIR /tmp bash -euc '
            shopt -s nullglob; nodes=(/dev/tenstorrent/*)
            [[ ${#nodes[@]} == 1 && ${nodes[0]} == /dev/tenstorrent/0 && -c ${nodes[0]} ]]
            [[ ! -e /dev/nvidia0 && ! -e /dev/dri ]]
            [[ $(findmnt -n -o OPTIONS --target /dev/shm) == ro,* ]]
            for lock in /dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe; do
                [[ $(stat -c "%d:%i" "$lock") == "$1" && -w "$lock" ]]
                [[ $(findmnt -n -o OPTIONS --target "$lock") == rw,* ]]
                printf "%s host device:inode=%s, same writable inode\n" "$lock" "$1"; shift
            done
            [[ $(stat -c "%d:%i" /tmp) == "$1" && -w /tmp ]]
            python3 -B "$2" lab-tmp-bind
            echo "Mount check passed: target node, shared locks, lab-backed /tmp"
        ' _ "${ids[@]}" "$(stat -c '%d:%i' "$out/tmp")" "$lab/.scratch/T010/tmpfile-host-repro.py"
    exit
fi
# Atomic one-shot claim. Existing directory forbids retry, including after any failure.
campaign="$out/authorized-sequence"
[[ ! -e "$campaign" && ! -L "$campaign" ]]
mkdir "$campaign"
exec > "$campaign/sequence.log" 2>&1
start=$(date --iso-8601=seconds)
preflight() {
    local run=$1 rc=0
    date --iso-8601=seconds
    [[ -c $node && $(basename "$(realpath -e "$cls/device")") == "$bdf" && $(realpath -e "$asic") == "$node" ]]
    printf 'target=%s BDF=%s ASIC=8FB73AF33254E512 AI_MHz=%s\n' "$node" "$bdf" "$(<"$cls/tt_aiclk")"
    [[ $(<"$cls/tt_aiclk") == 800 ]]
    fuser -v "$node" "${locks[@]}" > "$run/fuser.log" 2>&1 || rc=$?
    printf 'fuser_exit=%d\n' "$rc"
    [[ $rc == 1 && ! -s "$run/fuser.log" ]]
    lslocks -n -o PID,COMMAND,PATH > "$run/lslocks.log"
    if grep -E 'tenstorrent/0|TT_UMD_LOCK\..*_0_PCIe|tt-drisc-seats' "$run/lslocks.log"; then return 1; fi
    loginctl list-sessions --no-legend
    journalctl -k --since "$start" --no-pager > "$run/kernel-preflight.log"
    if grep -Ei '19:00\.0|tenstorrent|AER:|IOMMU.*fault' "$run/kernel-preflight.log"; then return 1; fi
    echo 'Preflight passed'
}
for kt in 1 2; do
    k=$((kt*32)); run="$campaign/k$k"; mkdir "$run"; mkdir "$run"/{home,tmp,cache,config,data,state}
    sha256sum -c .scratch/T011/authorized.sha256
    preflight "$run"
    d="$out/k$k"
    cmd=(timeout --verbose --signal=TERM --kill-after=5s 115s bwrap --die-with-parent --unshare-net
        --ro-bind / / --dev /dev --dev-bind "$node" "$node" "${mounts[@]}"
        --bind "$run" "$run" --bind "$run/tmp" /tmp --chdir "$run" --clearenv --setenv PATH "$PATH"
        --setenv HOME "$run/home" --setenv TMPDIR "$run/tmp" --setenv XDG_CACHE_HOME "$run/cache"
        --setenv XDG_CONFIG_HOME "$run/config" --setenv XDG_DATA_HOME "$run/data" --setenv XDG_STATE_HOME "$run/state"
        --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_HOME "$run" --setenv TT_METAL_CACHE "$run/cache/tt-metal"
        --setenv TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES 0 --setenv TT_VISIBLE_DEVICES "$bdf"
        --setenv CUDA_VISIBLE_DEVICES '' "$out/bfp2_reduce" "$kt" "$d/activation.bf16" "$d/weights.bfp2"
        "$d/control.bf16" "$d/expected.bf16" "$lab/probes/bfp2_reduce/kernels")
    printf 'launch:'; printf ' %q' "${cmd[@]}"; printf '\n'
    status=0; "${cmd[@]}" > "$run/device.log" 2>&1 || status=$?
    printf 'K=%s bounded_device_exit=%d\n' "$k" "$status"
    [[ $status == 0 ]] || exit 1
    grep -Fxq 'BF16 control mismatches=0 max_abs=0' "$run/device.log"
    grep -Fxq 'BFP2_B mismatches=0 max_abs=0' "$run/device.log"
    grep -Fxq 'explicit mesh close returned 1' "$run/device.log"
    grep -Fxq 'mesh wrapper released; awaiting process exit' "$run/device.log"
    journalctl -k --since "$start" --no-pager > "$run/kernel-postflight.log"
    if grep -Ei '19:00\.0|tenstorrent|AER:|IOMMU.*fault' "$run/kernel-postflight.log"; then exit 1; fi
    echo "K=$k pass and clean close"
done
echo 'sequence passed'
