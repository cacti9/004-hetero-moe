#!/bin/bash
# Proposed one-shot entry point; not authorization. Never run as an idle check.
set -euo pipefail
export PATH=/usr/bin:/bin
if [[ $# != 2 || $1 != --authorized-once || $2 != --confirmed-idle-and-lock-writes ]]; then
    printf 'Refusing launch. Requires separate approval/reservation of both cards and existing UMD lock writes.\n' >&2
    printf 'Usage (after authorization): bash probes/grouped_tt/run.sh --authorized-once --confirmed-idle-and-lock-writes\n' >&2
    exit 2
fi
umask 077
ulimit -c 0
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/../..")
cd "$lab"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
out="$lab/.scratch/T013"
run="$out/physical"
[[ $(realpath -e "$out") == "$out" && -x "$tt/python_env/bin/python" ]]
# Atomic claim and permanent guard, including failed preflight. Never reuse or remove on failure.
mkdir "$run"
exec > "$run/launch.log" 2>&1
mkdir "$run"/{home,tmp,cache,config,data,state,lock-mounts}

nodes=(/dev/tenstorrent/{0,1})
bdfs=(0000:19:00.0 0000:49:00.0)
asics=(8FB73AF33254E512 616688798A8467F5)
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_{0,1}_PCIe)
mounts=(--ro-bind "$run/lock-mounts" /dev/shm)
lock_ids=()
deny() { printf 'REFUSED: %s\n' "$*" >&2; exit 1; }

date --iso-8601=seconds
for i in "${!nodes[@]}"; do
    node=${nodes[i]}
    cls="/sys/class/tenstorrent/tenstorrent!$i"
    asic="/dev/tenstorrent/by-id/blackhole-${asics[i]}"
    [[ -c "$node" && ! -L "$node" && $(basename "$(realpath -e "$cls/device")") == "${bdfs[i]}" \
        && $(realpath -e "$asic") == "$node" ]] || deny "unexpected identity for $node"
    mhz=$(<"$cls/tt_aiclk")
    printf 'target=%s BDF=%s ASIC=%s AI_MHz=%s\n' "$node" "${bdfs[i]}" "${asics[i]}" "$mhz"
    [[ $mhz == 800 ]] || deny "unexpected clock for $node"
    mounts+=(--dev-bind "$node" "$node")
done
for lock in "${locks[@]}"; do
    [[ -f "$lock" && ! -L "$lock" && -w "$lock" ]] || deny "missing or unwritable shared lock $lock"
    : > "$run/lock-mounts/${lock##*/}"
    mounts+=(--bind "$lock" "$lock")
    lock_ids+=("$(stat -Lc '%d:%i' "$lock")")
done
shopt -s nullglob
seats=(/dev/shm/tt-drisc-seats/*)
rc=0
timeout --kill-after=2s 5s fuser -v "${nodes[@]}" "${locks[@]}" "${seats[@]}" > "$run/fuser.log" 2>&1 || rc=$?
printf 'fuser_exit=%s\n' "$rc"
[[ $rc == 1 && ! -s "$run/fuser.log" ]] || deny 'visible holders or fuser failed; see fuser.log'
timeout --kill-after=2s 5s lslocks -n -o PID,COMMAND,PATH > "$run/lslocks.log"
rc=0
grep -E '/dev/tenstorrent/|TT_UMD_LOCK\.|tt-drisc-seats' "$run/lslocks.log" || rc=$?
[[ $rc == 1 ]] || deny 'TT lock visible or lock-log check failed'
timeout --kill-after=2s 5s loginctl list-sessions --no-legend
# Exclude the recorded T006 crash. Any later matching line calls for review, not a retry.
timeout --kill-after=2s 5s journalctl -k --since '2026-12-24 18:17:54' --no-pager > "$run/kernel-preflight.log"
rc=0
grep -Ei '19:00\.0|49:00\.0|tenstorrent|AER:|IOMMU.*fault|libtt_metal\.so' "$run/kernel-preflight.log" || rc=$?
[[ $rc == 1 ]] || deny 'matching kernel event or journal check failed'
printf 'Preflight passed (visible host state only; operator reservation still required)\n'

cmd=(timeout --verbose --signal=TERM --kill-after=5s 55s bwrap --die-with-parent --unshare-net --unshare-pid
    --ro-bind / / --dev /dev --proc /proc "${mounts[@]}" --bind "$run" "$run" --bind "$run/tmp" /tmp
    --chdir "$run" --clearenv --setenv PATH "$PATH" --setenv HOME "$run/home" --setenv TMPDIR "$run/tmp"
    --setenv XDG_CACHE_HOME "$run/cache" --setenv XDG_CONFIG_HOME "$run/config"
    --setenv XDG_DATA_HOME "$run/data" --setenv XDG_STATE_HOME "$run/state"
    --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_HOME "$run" --setenv TT_METAL_CACHE "$run/cache/tt-metal"
    --setenv TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES 0
    --setenv TTNN_CONFIG_PATH "$run/config/ttnn.json" --setenv PYTHONNOUSERSITE 1
    --setenv OMP_NUM_THREADS 1 --setenv MKL_NUM_THREADS 1 --setenv OPENBLAS_NUM_THREADS 1
    --setenv CUDA_VISIBLE_DEVICES '' --setenv TT_VISIBLE_DEVICES "${bdfs[0]},${bdfs[1]}"
    --setenv T013_PREFLIGHT_PASSED 1
    "$tt/python_env/bin/python" -B "$lab/probes/grouped_tt/probe.py" --from-guarded-launcher)
printf 'existing shared lock inodes: %s\n' "${lock_ids[*]}"
printf 'launch:'; printf ' %q' "${cmd[@]}"; printf '\n'
rc=0
"${cmd[@]}" > "$run/worker.log" 2>&1 || rc=$?
printf 'bounded_worker_exit=%d\n' "$rc"
if [[ $rc == 0 ]]; then printf 'PASS: grouped worker exited cleanly\n'; fi
exit "$rc"
