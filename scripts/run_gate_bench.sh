#!/usr/bin/bash -p
# Offline-prepared benchmark launcher. Neither physical mode is approved by this file.
set -Eeuo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
umask 077
ulimit -c 0

[[ $# == 2 && ( $1 == --verify-manifest-only || $1 == --mount-check || $1 == --authorized-once ) &&
   $2 =~ ^[0-9a-f]{64}$ ]] || {
    echo 'usage: bash -p scripts/run_gate_bench.sh {--verify-manifest-only | --mount-check | --authorized-once} SEALED_MANIFEST_SHA256' >&2
    exit 2
}
mode=$1
seal=$2
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
cd "$lab"
out="$lab/.scratch/gate-launch"
manifest="$out/launch.sha256"
binary="$lab/.scratch/gate-bench/gate_bench_physical"
health="$lab/scripts/gate_health_t028.py"
bench="$lab/scripts/gate_bench_launch.py"
recovery="$lab/.scratch/T028/recovery.json"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
umd="$tt/tt_metal/third_party/umd"
bdf=0000:19:00.0
grid=11x10
rows=(1 2 4 8 32)

verify() {
    [[ $(realpath -e "$out") == "$out" && ! -L "$out" && -f "$manifest" && ! -L "$manifest" ]]
    printf '%s  %s\n' "$seal" "$manifest" | sha256sum --strict -c -
    sha256sum --strict -c "$manifest"
    [[ -f "$binary" && -x "$binary" && ! -L "$binary" ]]
    [[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
    [[ $(git --no-optional-locks -C "$umd" rev-parse HEAD) == b255b89df1d2529eb63dc0153237da6fa8635153 ]]
}
verify
if [[ $mode == --verify-manifest-only ]]; then
    echo "Gate benchmark seal verified: $seal"
    exit 0
fi

# Use a clean host environment when seeking approval; no env-based override is supported.
[[ $- == *p* && $EUID != 0 && -z ${BASH_ENV:-}${ENV:-}${LD_PRELOAD:-}${LD_LIBRARY_PATH:-}${LD_AUDIT:-} ]]
[[ -z ${TT_METAL_SIMULATOR:-}${TT_METAL_MOCK_CLUSTER_DESC_PATH:-}${TT_METAL_EMULE_MODE:-} &&
   -z ${T025_MANIFEST_DIR_OVERRIDE:-}${T026_MANIFEST_DIR_OVERRIDE:-}${T027_MANIFEST_DIR_OVERRIDE:-}${T028_MANIFEST_DIR_OVERRIDE:-} ]]

stop_log() {
    printf 'STOP status=%s line=%s time=%s\n' "$1" "$2" "$(date --iso-8601=ns)" >&2
}
trap 'stop_log "$?" "$LINENO"' ERR
short() { timeout --signal=TERM --kill-after=1s 2s "$@"; }

snapshot_target() { short python3 -IB "$health" identity "$recovery"; }
check_target() {
    local current
    current=$(snapshot_target) || return 1
    if [[ $current != "$snapshot" ]]; then
        echo "Target/lock snapshot changed: expected [$snapshot], got [$current]" >&2
        return 1
    fi
}
initialize_target() {
    snapshot=$(snapshot_target)
    read -r boot_id pci_id node_id arc_id chip_id barrier_id dma_id <<< "$snapshot"
    [[ $pci_id =~ ^(0|[1-9][0-9]{0,8})$ ]]
    node="/dev/tenstorrent/$pci_id"
    cls="/sys/class/tenstorrent/tenstorrent!$pci_id"
    locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_"${pci_id}"_PCIe)
    ids=("$arc_id" "$chip_id" "$barrier_id" "$dma_id")
    placeholders="$out/lock-mountpoints-$pci_id"
    printf 'target snapshot (boot, physical index, node, ARC/CHIP/MEM/DMA lock identities): %s\n' "$snapshot"
}
prepare_mounts() {
    local lock placeholder
    check_target
    [[ $(realpath -e "$placeholders") == "$placeholders" && ! -L "$placeholders" ]]
    mounts=(--ro-bind "$placeholders" /dev/shm)
    for lock in "${locks[@]}"; do
        placeholder="$placeholders/${lock##*/}"
        [[ -f "$placeholder" && ! -s "$placeholder" && ! -L "$placeholder" ]]
        mounts+=(--bind "$lock" "$lock")
    done
}
make_sandbox() {
    local run=$1 tmp_id; shift
    tmp_id=$(stat -c '%d:%i' "$run/tmp")
    sandbox=(bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev
        --dev-bind "$node" "$node" "${mounts[@]}" --bind "$run" "$run" --bind "$run/tmp" /tmp
        --chdir "$run" --clearenv --setenv PATH "$PATH" --setenv LC_ALL C
        --setenv HOME "$run/home" --setenv TMPDIR "$run/tmp" --setenv XDG_CACHE_HOME "$run/cache"
        --setenv XDG_CONFIG_HOME "$run/config" --setenv XDG_DATA_HOME "$run/data" --setenv XDG_STATE_HOME "$run/state"
        --setenv TT_METAL_RUNTIME_ROOT "$tt" --setenv TT_METAL_HOME "$run" --setenv TT_METAL_CACHE "$run/cache/tt-metal"
        --setenv TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES 0 --setenv TT_VISIBLE_DEVICES "$bdf"
        --setenv CUDA_VISIBLE_DEVICES '' bash "$lab/scripts/check_gate_mount_t026.sh"
        "$pci_id" "$node_id" "$tmp_id" "$lab/.scratch/T010/tmpfile-host-repro.py" "${ids[@]}" "$@")
}
show_command() { printf 'command:'; printf ' %q' "$@"; printf '\n'; }
new_run() { mkdir "$1"; mkdir "$1"/{home,tmp,cache,config,data,state}; }

# Always attempt all three holder captures, even if a holder is already found or one tool fails.
lock_and_holder_check() {
    local run=$1 phase=$2 rc=0 ok=0 clock grep_rc=0
    printf '%s holders start\n' "$phase"
    short cp -- "/proc/driver/tenstorrent/$pci_id/pids" "$run/kmd-holders-$phase.log" &&
        [[ -f "$run/kmd-holders-$phase.log" && ! -s "$run/kmd-holders-$phase.log" ]] || ok=1
    short fuser -v "$node" "${locks[@]}" > "$run/fuser-$phase.log" 2>&1 || rc=$?
    printf '%s fuser_exit=%d\n' "$phase" "$rc"
    [[ $rc == 1 && ! -s "$run/fuser-$phase.log" ]] || ok=1
    if short lslocks --notruncate -n -o PID,COMMAND,PATH > "$run/lslocks-$phase.log"; then
        grep -Ei -- "tenstorrent/${pci_id}([[:space:]]|$)|TT_UMD_LOCK\\.[^/[:space:]]*_${pci_id}_PCIe([[:space:]]|$)|tt-drisc-seats" \
            "$run/lslocks-$phase.log" || grep_rc=$?
        [[ $grep_rc == 1 ]] || ok=1
    else
        ok=1
    fi
    check_target || ok=1
    clock=$(short awk '1' "$cls/tt_aiclk") || ok=1
    printf 'target=%s BDF=%s ASIC=8FB73AF33254E512 AI_MHz=%s (%s)\n' "$node" "$bdf" "$clock" "$phase"
    [[ $clock == 800 ]] || ok=1
    return "$ok"
}

idle_checks() {
    local run=$1
    lock_and_holder_check "$run" preflight
    ps -eo pid=,comm=,args= | awk -v self="$$" '
        $1 != self && ($2 ~ /^(bfp2_|gate_multicore|gate_bench)/ ||
         (($2 == "bash" || $2 ~ /^run_/) &&
          $0 ~ /(run_gate_t02[5-8]\.sh|run_gate_bench\.sh|run_bfp2_t017\.sh|run_t010\.sh|run_authorized\.sh) --(authorized|mount-check)/)) {print}
    ' > "$run/overlap-preflight.log"
    [[ ! -s "$run/overlap-preflight.log" ]]
    loginctl list-sessions --no-legend
}

mount_run="$out/mount-approved-probe"
mount_pass="$mount_run/passed"
campaign="$out/authorized-benchmark"
if [[ $mode == --mount-check ]]; then
    [[ ! -e "$campaign" && ! -L "$campaign" ]]
    new_run "$mount_run"
    exec > "$mount_run/sequence.log" 2>&1
    initialize_target
    idle_checks "$mount_run"
    timeout --signal=TERM --kill-after=2s 35s python3 -IB "$health" sample "$recovery" "$mount_run/health-preflight"
    mkdir "$placeholders"
    for lock in "${locks[@]}"; do (set -o noclobber; : > "$placeholders/${lock##*/}"); done
    prepare_mounts
    make_sandbox "$mount_run"
    cmd=(timeout --verbose --signal=TERM --kill-after=5s 25s "${sandbox[@]}")
    show_command "${cmd[@]}"
    "${cmd[@]}"
    lock_and_holder_check "$mount_run" postflight
    (set -o noclobber; printf '%s\n%s\n' "$seal" "$snapshot" > "$mount_pass")
    echo 'Benchmark mount probe passed; no workload invoked'
    exit 0
fi

[[ -f "$mount_pass" && ! -L "$mount_pass" && $(realpath -e "$mount_run") == "$mount_run" ]]
mkdir "$campaign"  # atomic and never removed by this launcher; consumes authorization once
exec > "$campaign/sequence.log" 2>&1
printf 'P150a-only sequential gate benchmark start %s seal=%s\n' "$(date --iso-8601=ns)" "$seal"
initialize_target
[[ $(<"$mount_pass") == "$seal"$'\n'"$snapshot" ]]
previous="$mount_run/health-preflight"
for row in "${rows[@]}"; do
    run="$campaign/r$row"
    new_run "$run"
    prepare_mounts
    make_sandbox "$run" "$binary" "$row" "$lab/.scratch/T022" \
        "$lab/probes/gate_multicore/kernels" "$grid" 10 200 --physical-authorized
    cmd=(timeout --verbose --signal=TERM --kill-after=5s 115s "${sandbox[@]}")
    show_command "${cmd[@]}"
    idle_checks "$run"
    # Reuse the complete pre/post T028 policy, keeping the previous capture as a cross-row anchor.
    timeout --signal=TERM --kill-after=2s 35s python3 -IB "$health" sample "$recovery" "$run/health-preflight" "$previous" 0
    check_target
    printf 'rows=%s grid=%s launch=%s\n' "$row" "$grid" "$(date --iso-8601=ns)"
    status=0
    "${cmd[@]}" > "$run/device.log" 2>&1 || status=$?
    # Protect the contemporaneous holder sample from any journal or device-log rejection.
    # Even failure to obtain a monotonic exit marker must not suppress the holder captures.
    marker_rc=0; exit_us=$(short python3 -IB "$health" clock) || marker_rc=$?
    printf 'rows=%s bounded_device_exit=%d exit_marker_us=%s marker_status=%d\n' "$row" "$status" "$exit_us" "$marker_rc"
    holder_rc=0; lock_and_holder_check "$run" immediate || holder_rc=$?
    immediate_rc=0; short python3 -IB "$bench" immediate "$recovery" "$run" || immediate_rc=$?
    log_rc=0; short python3 -IB "$bench" log "$run/device.log" "$pci_id" "$row" > "$run/parsed-metrics.json" || log_rc=$?
    journal_rc=0
    if [[ $marker_rc == 0 && $exit_us =~ ^[1-9][0-9]*$ ]]; then
        # The passive wait is the last gate and enforces the absolute exit-based deadline.
        python3 -IB "$bench" postflight "$recovery" "$run" "$exit_us" || journal_rc=$?
    else
        journal_rc=1
    fi
    printf 'rows=%s gates: device=%d immediate_holders=%d immediate_metadata=%d journal=%d log=%d\n' \
        "$row" "$status" "$holder_rc" "$immediate_rc" "$journal_rc" "$log_rc"
    [[ $status == 0 && $holder_rc == 0 && $immediate_rc == 0 && $journal_rc == 0 && $log_rc == 0 ]]
    printf 'rows=%s PASS at=%s\n' "$row" "$(date --iso-8601=ns)"
    previous="$run/health-postflight"
done
printf 'ALL FIVE ROWS PASSED at=%s\n' "$(date --iso-8601=ns)"
