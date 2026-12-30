#!/usr/bin/env bash
# T025 guarded single-card P150a one-shot launcher for multicore BF16 x BFP2_B gate smoke test.
# Adapted from T017 (scripts/run_bfp2_t017.sh). No retries, resets, or recovery.
# Physical execution requires fresh explicit operator authorization (--authorized-once).
set -Eeuo pipefail
export PATH=/usr/bin:/bin
umask 077
ulimit -c 0

[[ $# == 1 && ( $1 == --verify-manifest-only || $1 == --mount-check || $1 == --authorized-once ) ]] || {
    echo 'usage: run_gate_t025.sh {--verify-manifest-only | --mount-check | --authorized-once}' >&2
    exit 2
}
mode=$1

lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
cd "$lab"
out="$lab/.scratch/T025"
# Allow redirecting manifest dir ONLY in pure-offline --verify-manifest-only tamper tests.
if [[ $mode == --verify-manifest-only && -n ${T025_MANIFEST_DIR_OVERRIDE:-} ]]; then
    out=$(realpath -e "$T025_MANIFEST_DIR_OVERRIDE")
fi
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
tt_rev=cbd2992f8c73d2f440aa67626cb841eb1510b814
node=/dev/tenstorrent/0
cls='/sys/class/tenstorrent/tenstorrent!0'
asic=/dev/tenstorrent/by-id/blackhole-8FB73AF33254E512
bdf=0000:19:00.0
expected_grid=11x10
active_rows=1
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe)

[[ $(realpath -e "$out") == "$out" && ! -L "$out" ]]

verify() {
    [[ -f "$out/authorized.sha256" && ! -L "$out/authorized.sha256" ]]
    [[ -f "$out/launch_config.json" && ! -L "$out/launch_config.json" ]]
    sha256sum -c "$out/authorized.sha256"
    [[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == "$tt_rev" ]]
    python3 -B -c '
import json, sys
cfg = json.loads(open(sys.argv[1]).read())
assert cfg["pci_bdf"] == "0000:19:00.0"
assert cfg["expected_asic"] == "8FB73AF33254E512"
assert cfg["expected_grid"] == "11x10"
assert cfg["active_rows"] == 1
assert cfg["padded_rows"] == 32
assert cfg["K"] == 5120 and cfg["N"] == 2304
assert cfg["fp32_dest_acc_en"] is True
assert cfg["math_fidelity"] == "HiFi4"
assert cfg["dram_programmable_cores"] == 0
assert cfg["max_relative_l2"] == 0.10
assert cfg["max_abs_error"] == 0.75
assert cfg["timeout_term_s"] == 115 and cfg["timeout_kill_after_s"] == 5
assert cfg["tt_metal_revision"] == "cbd2992f8c73d2f440aa67626cb841eb1510b814"
' "$out/launch_config.json"
}

if [[ $mode == --verify-manifest-only ]]; then
    verify
    echo "T025 manifest and launch configuration verified: $out"
    exit 0
fi

# Physical modes refuse any override or simulator/mock/emule env leakage.
[[ -z ${T025_MANIFEST_DIR_OVERRIDE:-} ]]
[[ -z ${TT_METAL_SIMULATOR:-} && -z ${TT_METAL_MOCK_CLUSTER_DESC_PATH:-} && -z ${TT_METAL_EMULE_MODE:-} ]]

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
        --setenv CUDA_VISIBLE_DEVICES '' bash "$lab/scripts/check_gate_mount_t025.sh"
        "$node_id" "$(stat -c '%d:%i' "$run/tmp")" "$lab/.scratch/T010/tmpfile-host-repro.py" "${ids[@]}" "$@")
}

show_command() { printf 'command:'; printf ' %q' "$@"; printf '\n'; }
new_run() { mkdir "$1"; mkdir "$1"/{home,tmp,cache,config,data,state}; }

placeholders="$out/lock-mountpoints"

if [[ $mode == --mount-check ]]; then
    verify
    [[ ! -e "$out/authorized-smoke" && ! -L "$out/authorized-smoke" ]]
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
    printf 'validated T025 mount namespace (no accelerator open)\n' > "$out/mount-check.passed"
    exit 0
fi

# --authorized-once: requires prior mount-check pass and consumes atomic one-shot directory.
[[ -f "$out/mount-check.passed" && ! -L "$out/mount-check.passed" ]]
[[ $(realpath -e "$placeholders") == "$placeholders" ]]

campaign="$out/authorized-smoke"
mkdir "$campaign"
exec > "$campaign/sequence.log" 2>&1
trap 'rc=$?; printf "STOP status=%d line=%s time=%s\n" "$rc" "$LINENO" "$(date --iso-8601=ns)" >&2' ERR
printf 'T025 P150a-only multicore gate smoke start %s\n' "$(date --iso-8601=ns)"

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
        $1 != self && ($2 ~ /^(bfp2_|gate_multicore)/ ||
         ($2 == "bash" && $0 ~ /(run_gate_t025\.sh|run_bfp2_t017\.sh|run_t010\.sh|run_authorized\.sh) --authorized[^ ]*$/)) {print}
    ' > "$run/overlap-preflight.log"
    [[ ! -s "$run/overlap-preflight.log" ]]
    loginctl list-sessions --no-legend
    journalctl -k -b -n 1 --no-pager -o json > "$run/journal-available.log" 2>&1
    grep -q '"_TRANSPORT":"kernel"' "$run/journal-available.log"
    journalctl -k -b --no-pager > "$run/kernel-preflight.log" 2>&1
    no_matches "$fault_pattern" "$run/kernel-preflight.log"
    echo 'Fresh preflight passed'
}

pass_log() {
    python3 -B -c '
import re, sys
text = open(sys.argv[1]).read()
lines = text.splitlines()
milestones = [
    "RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0",
    "unit mesh open returned",
    "live grid verified: 11x10 (cores=72, ranges=2)",
    "begin BF16 control",
    "BF16 control: program constructed (cores=72, ranges=2, fp32_dest_acc_en=1, math_fidelity=HiFi4)",
    "BF16 control: upload complete",
    "BF16 control: enqueue workload (includes kernel JIT on cache miss)",
    "BF16 control: workload enqueue returned; reading output",
    "BF16 control: readback complete",
    "BF16 control: queue drained",
    "BF16 control: stage resources released",
    "begin BFP2_B",
    "BFP2_B: program constructed (cores=72, ranges=2, fp32_dest_acc_en=1, math_fidelity=HiFi4)",
    "BFP2_B: upload complete",
    "BFP2_B: enqueue workload (includes kernel JIT on cache miss)",
    "BFP2_B: workload enqueue returned; reading output",
    "BFP2_B: readback complete",
    "BFP2_B: queue drained",
    "BFP2_B: stage resources released",
    "queues drained; closing mesh",
    "explicit mesh close returned 1",
    "mesh wrapper released; awaiting process exit",
]
pos = 0
for m in milestones:
    try:
        idx = lines.index(m, pos)
    except ValueError:
        sys.exit(f"missing or out-of-order milestone: {m}")
    pos = idx + 1
for stage in ("BF16 control", "BFP2_B"):
    pat = re.compile(rf"^{re.escape(stage)} relative_l2=([0-9eE.+\\-]+) max_abs=([0-9eE.+\\-]+) nonfinite=(\d+) padding_nonzero=(\d+)$")
    matches = [pat.match(l) for l in lines if pat.match(l)]
    if len(matches) != 1:
        sys.exit(f"expected one metric line for {stage}, found {len(matches)}")
    rel, maxabs, nf, pad = float(matches[0].group(1)), float(matches[0].group(2)), int(matches[0].group(3)), int(matches[0].group(4))
    if not (nf == 0 and pad == 0 and rel <= 0.10 and maxabs <= 0.75):
        sys.exit(f"{stage} failed numerical gate: rel={rel} maxabs={maxabs} nf={nf} pad={pad}")
assert re.search(r"^descriptor=.* logical=0 BDF=0000:19:00\.0$", text, re.M)
assert "TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0" in text
assert "Opening local chip ids/PCIe ids: {0}/[0] and remote chip ids {}" in text
assert "Closing devices in cluster completed." in text
assert "Cluster destructor completed." in text
allowed = ("using regular pages; pre-allocate hugepages", "Unknown motherboard", "No Physical Grouping Descriptor file found")
for l in lines:
    if re.search(r"\| (warning|error|critical|fatal) +\|", l) and not any(a in l for a in allowed):
        sys.exit(f"unexpected runtime warning/error: {l}")
' "$1"
}

run="$campaign/r${active_rows}"
new_run "$run"
verify
prepare_mounts
make_sandbox "$run" "$out/gate_multicore_physical" "$active_rows" "$lab/.scratch/T022" \
    "$lab/probes/gate_multicore/kernels" "$expected_grid" --physical-authorized
cmd=(timeout --verbose --signal=TERM --kill-after=5s 115s "${sandbox[@]}")
show_command "${cmd[@]}"
preflight "$run"
printf 'rows=%s grid=%s launch=%s\n' "$active_rows" "$expected_grid" "$(date --iso-8601=ns)"
status=0; "${cmd[@]}" > "$run/device.log" 2>&1 || status=$?
printf 'rows=%s bounded_device_exit=%d at=%s\n' "$active_rows" "$status" "$(date --iso-8601=ns)"
journalctl -k -b --no-pager > "$run/kernel-postflight.log" 2>&1
no_matches "$fault_pattern" "$run/kernel-postflight.log"
diff -u "$run/kernel-preflight.log" "$run/kernel-postflight.log" > "$run/kernel-journal.diff" || {
    echo 'kernel journal changed during run; inspect kernel-journal.diff' >&2
    exit 1
}
[[ $status == 0 ]]
pass_log "$run/device.log"
lock_and_holder_check "$run" postflight
printf 'rows=%s pass and clean close/postflight at=%s\n' "$active_rows" "$(date --iso-8601=ns)"
echo 'T025 single-card smoke test passed'
