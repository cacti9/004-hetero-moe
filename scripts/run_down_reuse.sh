#!/usr/bin/bash -p
# Offline-prepared T136 paired down probe. Neither physical mode is approved by this file.
set -Eeuo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
umask 077
ulimit -c 0

if ! [[ ${2:-} =~ ^[0-9a-f]{64}$ &&
        ( ( $# == 2 && ( $1 == --verify-manifest-only || $1 == --mount-check ) ) ||
          ( $# == 4 && $1 == --authorized-once && $3 == --attest-clean-entry && $4 == --attest-handoff-reviewed ) ) ]]; then
    echo 'usage: exec bash -p scripts/run_down_reuse.sh {--verify-manifest-only | --mount-check} SEALED_MANIFEST_SHA256' >&2
    echo '   or: exec bash -p scripts/run_down_reuse.sh --authorized-once SEALED_MANIFEST_SHA256 --attest-clean-entry --attest-handoff-reviewed' >&2
    exit 2
fi
mode=$1
seal=$2
# No env-based physical overrides; refuse before invoking any helper.
if [[ $mode != --verify-manifest-only ]]; then
    [[ $- == *p* && $EUID != 0 && -z ${BASH_ENV:-}${ENV:-}${LD_PRELOAD:-}${LD_LIBRARY_PATH:-}${LD_AUDIT:-} &&
       ! -v TT_METAL_SIMULATOR && ! -v TT_METAL_MOCK_CLUSTER_DESC_PATH && ! -v TT_METAL_EMULE_MODE &&
       ! -v TT_METAL_SLOW_DISPATCH_MODE &&
       -z ${T025_MANIFEST_DIR_OVERRIDE:-}${T026_MANIFEST_DIR_OVERRIDE:-}${T027_MANIFEST_DIR_OVERRIDE:-}${T028_MANIFEST_DIR_OVERRIDE:-} ]] || {
        echo 'T136 down-only requires non-root bash -p and a clean physical host environment' >&2
        exit 2
    }
fi
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
cd "$lab"
out="$lab/.scratch/T140"
manifest="$out/launch.sha256"
binary="$lab/.scratch/T140/down_reuse_physical"
health="$lab/scripts/gate_m8_reviewed.py"
smoke="$lab/scripts/down_reuse_launch.py"
fixture="$lab/.scratch/T121"
frozen="$lab/probes/down_reuse/kernels"
kernels="$lab/probes/down_handoff/kernels"
recovery="$lab/.scratch/T028/recovery.json"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
umd="$tt/tt_metal/third_party/umd"
bdf=0000:19:00.0
grid=11x10

verify() {
    [[ $(realpath -e "$out") == "$out" && ! -L "$out" && -f "$manifest" && ! -L "$manifest" ]]
    printf '%s  %s\n' "$seal" "$manifest" | sha256sum --strict -c -
    sha256sum --quiet --strict -c "$manifest"
    case_seal=$(awk -v p="$lab/.scratch/T140/case-inputs.sha256" '$2 == p { print $1 }' "$manifest")
    [[ $case_seal =~ ^[0-9a-f]{64}$ ]]
    [[ -f "$binary" && -x "$binary" && $(realpath -e "$binary") == "$binary" ]]
    for path in "$fixture" "$frozen" "$kernels" "$health" "$smoke" "$recovery"; do
        [[ $(realpath -e "$path") == "$path" && ! -L "$path" ]]
    done
    [[ $(ulimit -l) == unlimited || $(ulimit -l) -ge 2560 ]]
    [[ ! -e /etc/ld.so.preload && ! -L /etc/ld.so.preload ]]
    [[ $(env -i PATH="$PATH" LC_ALL=C git --no-optional-locks -C "$tt" rev-parse HEAD) == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
    [[ $(env -i PATH="$PATH" LC_ALL=C git --no-optional-locks -C "$umd" rev-parse HEAD) == b255b89df1d2529eb63dc0153237da6fa8635153 ]]
}
verify
if [[ $mode == --verify-manifest-only ]]; then
    echo "T136 down-only seal verified: $seal"
    exit 0
fi

stop_log() {
    printf 'STOP status=%s line=%s time=%s\n' "$1" "$2" "$(date --iso-8601=ns)" >&2
}
trap 'stop_log "$?" "$LINENO"' ERR
short() { timeout --signal=TERM --kill-after=1s 2s "$@"; }

snapshot_target() { short python3 -IBS "$health" identity "$recovery"; }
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
    [[ $pci_id == 1 ]] || { echo "Expected physical PCIe index 1; got [$pci_id]" >&2; return 1; }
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
        --setenv CUDA_VISIBLE_DEVICES '' bash -p "$lab/scripts/check_down_reuse_mount.sh"
        "$pci_id" "$node_id" "$tmp_id" "$lab/.scratch/T010/tmpfile-host-repro.py" "${ids[@]}" "$seal" "$case_seal" "$@")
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

overlap_check() {
    local run=$1 phase=${2:-preflight}
    ps -eo pid=,comm=,args= | awk -v self="$$" '
        $1 != self && ($2 ~ /^(bfp2_|gate_multicore|gate_bench|expert_host|expert_bench|tt_echo|gate_m8|gate_reader|gate_overlap|expert_m8|expert_staged|expert_bfp8|down_reuse|down_handoff|basalt|metal_host|host_echo)/ ||
         (($2 == "bash" || $2 == "sh" || $2 ~ /^run_/) &&
          $0 ~ /(run_gate_t02[5-8]\.sh|run_gate_bench\.sh|run_bfp2_t017\.sh|run_t010\.sh|run_authorized\.sh|run_expert_(smoke|bench)\.sh|run_tt_echo(_v2)?\.sh|run_gate_m8(_v2)?\.sh|run_gate_reader\.sh|run_gate_overlap\.sh|run_expert_m8(_v2)?\.sh|run_expert_staged\.sh|run_expert_bfp8\.sh|run_down_reuse\.sh|run_basalt_[a-z0-9_]+\.sh) --(authorized|mount-check)/) ||
         (($2 == "bash" || $2 == "sh" || $2 ~ /^run_/) && $0 ~ /run_basalt_[a-z0-9_]+\.sh/) ||
         ($2 ~ /^python/ && $0 ~ /(run_host_echo_t029\.py authorized-once|basalt_[a-z0-9_]+\.py)/)) {print}
    ' > "$run/overlap-$phase.log" || return $?
    [[ ! -s "$run/overlap-$phase.log" ]]
}

idle_checks() {
    local run=$1
    lock_and_holder_check "$run" preflight
    overlap_check "$run"
    short loginctl list-sessions --no-legend
}

mount_run="$out/mount-approved-probe"
mount_pass="$mount_run/passed"
campaign="$out/authorized-down-reuse"
if [[ $mode == --mount-check ]]; then
    [[ ! -e "$campaign" && ! -L "$campaign" ]]
    new_run "$mount_run"
    exec > "$mount_run/sequence.log" 2>&1
    initialize_target
    idle_checks "$mount_run"
    timeout --signal=TERM --kill-after=2s 35s python3 -IBS "$health" sample "$recovery" "$mount_run/health-preflight"
    mkdir "$placeholders"
    for lock in "${locks[@]}"; do (set -o noclobber; : > "$placeholders/${lock##*/}"); done
    prepare_mounts
    make_sandbox "$mount_run"
    cmd=(timeout --verbose --signal=TERM --kill-after=5s 25s "${sandbox[@]}")
    show_command "${cmd[@]}"
    status=0; "${cmd[@]}" || status=$?
    holder_rc=0; lock_and_holder_check "$mount_run" postflight || holder_rc=$?
    overlap_check "$mount_run" postflight
    [[ $status == 0 && $holder_rc == 0 ]]
    (set -o noclobber; printf '%s\n%s\n' "$seal" "$snapshot" > "$mount_pass")
    echo 'T136 down-only mount check passed; no workload invoked'
    exit 0
fi

[[ -f "$mount_pass" && ! -L "$mount_pass" && $(realpath -e "$mount_run") == "$mount_run" ]]
mkdir "$campaign"  # Atomic, never removed, and consumes the one authorized attempt even on later failure.
exec > "$campaign/sequence.log" 2>&1
printf 'P150a-only T136 down-only start %s seal=%s operator-attests-clean-entry-and-handoff-reviewed\n' "$(date --iso-8601=ns)" "$seal"
initialize_target
[[ $(<"$mount_pass") == "$seal"$'\n'"$snapshot" ]]
previous="$mount_run/health-preflight"
for rows in 1; do
        run="$campaign/r$rows"
        new_run "$run"
        prepare_mounts
        make_sandbox "$run" "$binary" "$rows" "$fixture" "$frozen" "$kernels" "$grid" --physical-authorized
        cmd=(timeout --verbose --signal=TERM --kill-after=5s 115s "${sandbox[@]}")
        show_command "${cmd[@]}"
        idle_checks "$run"
        timeout --signal=TERM --kill-after=2s 35s python3 -IBS "$health" sample "$recovery" "$run/health-preflight" "$previous" 0
        overlap_check "$run" prelaunch
        check_target
        printf 'case=r%s launch=%s\n' "$rows" "$(date --iso-8601=ns)"
        status=0; "${cmd[@]}" > "$run/device.log" 2>&1 || status=$?
        # Preserve all independent postflight evidence even after failure. Do not advance the campaign.
        marker_rc=0; exit_us=$(short python3 -IBS "$health" clock) || marker_rc=$?
        printf 'case=r%s bounded_device_exit=%d exit_marker_us=%s marker_status=%d\n' "$rows" "$status" "$exit_us" "$marker_rc"
        holder_rc=0; lock_and_holder_check "$run" immediate || holder_rc=$?
        overlap_rc=0; overlap_check "$run" immediate || overlap_rc=$?
        immediate_rc=0; short python3 -IBS "$smoke" immediate "$recovery" "$run" || immediate_rc=$?
        log_rc=0; short python3 -IBS "$smoke" log "$run/device.log" > "$run/parsed-metrics.json" || log_rc=$?
        journal_rc=0
        if [[ $marker_rc == 0 && $exit_us =~ ^[1-9][0-9]*$ ]]; then
            timeout --signal=TERM --kill-after=2s 110s python3 -IBS "$smoke" postflight "$recovery" "$run" "$exit_us" || journal_rc=$?
        else
            journal_rc=1
        fi
        audit_rc=0
        timeout --signal=TERM --kill-after=2s 15s python3 -IBS "$smoke" artifacts "$run" > "$run/jit-audit.json" || audit_rc=$?
        printf 'case=r%s gates: device=%d immediate_holders=%d immediate_metadata=%d journal=%d log=%d artifacts=%d overlap=%d\n' \
            "$rows" "$status" "$holder_rc" "$immediate_rc" "$journal_rc" "$log_rc" "$audit_rc" "$overlap_rc"
        [[ $overlap_rc == 0 && $status == 0 && $holder_rc == 0 && $immediate_rc == 0 && $journal_rc == 0 && $log_rc == 0 && $audit_rc == 0 ]]
        lock_and_holder_check "$run" postflight
        overlap_check "$run" postflight
        printf 'case=r%s PASS at=%s\n' "$rows" "$(date --iso-8601=ns)"
        previous="$run/health-postflight"
        (set -o noclobber; printf '%s\n' "$seal" > "$campaign/r$rows-passed")
done
echo 'T136 DOWN PAIR CASE PASSED'
