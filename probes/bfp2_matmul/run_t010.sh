#!/usr/bin/env bash
# C007 T010: exact target and existing shared UMD inodes only; one guarded run per explicit authorization.
set -euo pipefail
export PATH=/usr/bin:/bin
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/../..")
cd "$lab"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
out="$lab/.scratch/T010"
run="$out/physical"
extra_mounts=()
node=/dev/tenstorrent/0
cls='/sys/class/tenstorrent/tenstorrent!0'
asic=/dev/tenstorrent/by-id/blackhole-8FB73AF33254E512
bdf=0000:19:00.0
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe)
[[ $# == 1 && ( "$1" == --mount-check || "$1" == --authorized-lab-tmp-once ) ]] || exit 2
if [[ $1 == --authorized-lab-tmp-once ]]; then
    # Separate authorization after physical/ exited 1; leave all of its evidence intact.
    grep -Fxq 'bounded_device_exit=1' "$run/launch.log"
fi
run="$out/physical-lab-tmp"
[[ $(realpath -e "$out") == "$out" && ! -e "$run" && ! -L "$run" ]]
sha256sum -c .scratch/T007/SHA256SUMS
[[ $(sha256sum "$out/bfp2_matmul" | cut -d' ' -f1) == "$(awk '$2 ~ /\/T010\/bfp2_matmul$/ {print $1}' "$out/offline.log")" ]]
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
    # No accelerator is opened: inside the mount namespace, stat device/lock metadata only.
    bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev \
        --dev-bind "$node" "$node" "${mounts[@]}" --bind "$out/tmp" /tmp \
        --clearenv --setenv PATH "$PATH" --setenv TMPDIR /tmp bash -euc '
            shopt -s nullglob
            nodes=(/dev/tenstorrent/*)
            [[ ${#nodes[@]} == 1 && ${nodes[0]} == /dev/tenstorrent/0 && -c ${nodes[0]} ]]
            [[ ! -e /dev/nvidia0 && ! -e /dev/dri ]]
            [[ $(findmnt -n -o OPTIONS --target /dev/shm) == ro,* ]]
            for lock in /dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe; do
                [[ $(stat -c "%d:%i" "$lock") == "$1" && -w "$lock" ]]
                opt=$(findmnt -n -o OPTIONS --target "$lock"); [[ $opt == rw,* ]]
                printf "%s host device:inode=%s, same writable inode\n" "$lock" "$1"
                shift
            done
            [[ $(stat -c "%d:%i" /tmp) == "$1" && -w /tmp ]]
            python3 -B "$2" lab-tmp-bind
            echo "Mount check passed: only target accelerator node, shared lock inodes unchanged, lab-backed /tmp"
        ' _ "${ids[@]}" "$(stat -c '%d:%i' "$out/tmp")" "$out/tmpfile-host-repro.py"
    exit
fi

# Claim this one-shot run directory before opening the device; no retry path.
mkdir "$run"
mkdir "$run"/{home,tmp,cache,config,data,state}
extra_mounts=(--bind "$run/tmp" /tmp)
exec > "$run/launch.log" 2>&1
preflight() {
    date --iso-8601=seconds
    [[ -c $node && $(basename "$(realpath -e "$cls/device")") == "$bdf" && $(realpath -e "$asic") == "$node" ]]
    printf 'target=%s BDF=%s ASIC=8FB73AF33254E512 AI_MHz=%s\n' "$node" "$bdf" "$(<"$cls/tt_aiclk")"
    [[ $(<"$cls/tt_aiclk") == 800 ]]
    local rc=0
    fuser -v "$node" "${locks[@]}" > "$run/fuser.log" 2>&1 || rc=$?
    printf 'fuser_exit=%d\n' "$rc"
    [[ $rc == 1 && ! -s "$run/fuser.log" ]]
    lslocks -n -o PID,COMMAND,PATH > "$run/lslocks.log"
    if grep -E 'tenstorrent/0|TT_UMD_LOCK\..*_0_PCIe|tt-drisc-seats' "$run/lslocks.log"; then return 1; fi
    loginctl list-sessions --no-legend
    journalctl -k --since '2026-12-24 18:17:54' --no-pager > "$run/kernel-preflight.log"
    if grep -Ei '19:00\.0|tenstorrent|AER:|IOMMU.*fault' "$run/kernel-preflight.log"; then return 1; fi
    printf 'Preflight passed (no visible host holders or new matching kernel faults)\n'
}

# Time-limit the sandbox and its child process group, keeping hard stop at 120 s.
# The only writable host paths outside the lab are mounts of the existing target lock inodes.
cmd=(timeout --verbose --signal=TERM --kill-after=5s 115s bwrap --die-with-parent --unshare-net
    --ro-bind / / --dev /dev --dev-bind "$node" "$node" "${mounts[@]}"
    --bind "$run" "$run" "${extra_mounts[@]}" --chdir "$run" --clearenv --setenv PATH "$PATH"
    --setenv HOME "$run/home" --setenv TMPDIR "$run/tmp" --setenv XDG_CACHE_HOME "$run/cache"
    --setenv XDG_CONFIG_HOME "$run/config" --setenv XDG_DATA_HOME "$run/data" --setenv XDG_STATE_HOME "$run/state"
    --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_HOME "$run" --setenv TT_METAL_CACHE "$run/cache/tt-metal"
    --setenv TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES 0 --setenv TT_VISIBLE_DEVICES "$bdf"
    --setenv CUDA_VISIBLE_DEVICES '' "$out/bfp2_matmul" "$lab/.scratch/T007/weights.bin"
    "$lab/.scratch/T007/expected.bin" "$lab/probes/bfp2_matmul/kernels")
preflight
printf 'launch:'; printf ' %q' "${cmd[@]}"; printf '\n'
status=0
"${cmd[@]}" > "$run/device.log" 2>&1 || status=$?
printf 'bounded_device_exit=%d\n' "$status"
date --iso-8601=seconds
exit "$status"
