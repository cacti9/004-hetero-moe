#!/usr/bin/bash -p
# Verify effective sandbox mounts before the fixed T136 down-only invocation. No device opens here.
set -euo pipefail
[[ $# == 10 || $# == 17 ]]
pci_id=$1; node_id=$2; tmp_id=$3; helper=$4; shift 4
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")
binary="$lab/.scratch/T140/down_reuse_physical"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
[[ $pci_id == 1 && $helper == "$lab/.scratch/T010/tmpfile-host-repro.py" ]]
[[ ${TT_VISIBLE_DEVICES:-} == 0000:19:00.0 && ${TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES:-} == 0 &&
   ${TT_METAL_RUNTIME_ROOT:-} == "$tt" && -v CUDA_VISIBLE_DEVICES && -z $CUDA_VISIBLE_DEVICES &&
   ! -v TT_METAL_SIMULATOR && ! -v TT_METAL_MOCK_CLUSTER_DESC_PATH && ! -v TT_METAL_EMULE_MODE &&
   ! -v TT_METAL_SLOW_DISPATCH_MODE ]]
shopt -s nullglob dotglob
nodes=(/dev/tenstorrent/*)
[[ ${#nodes[@]} == 1 && ${nodes[0]} == "/dev/tenstorrent/$pci_id" ]]
policy=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/gate_policy_t026.py")
python3 -IBS "$policy" bound-node "$pci_id" "$node_id"
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_"${pci_id}"_PCIe)
accelerators=(/dev/dri /dev/nvidia* /dev/kfd /dev/vfio)
for path in "${accelerators[@]}"; do [[ ! -e $path && ! -L $path ]]; done
# statvfs reports the effective mount even when Bubblewrap stacks two mounts
# on /tmp or /dev/shm; findmnt -T can print the hidden mount as well.
python3 -IBS -c '
import os, sys
ro = sys.argv[1:sys.argv.index("--rw")]
rw = sys.argv[sys.argv.index("--rw") + 1:]
for expected_ro, paths in ((True, ro), (False, rw)):
    for path in paths:
        actual_ro = bool(os.statvfs(path).f_flag & os.ST_RDONLY)
        if actual_ro != expected_ro:
            sys.exit(f"unexpected mount flags for {path}: read-only={actual_ro}")
' / /dev/shm "$binary" "$tt" "$tt/build-arch" "$tt/runtime/sfpi/compiler" /usr \
    "$lab/.scratch/T121" "$lab/probes/expert_bfp8/kernels" "$lab/probes/down_reuse/kernels" "$lab/probes/down_handoff/kernels" "$lab/.scratch/T140/case-inputs.sha256" \
    --rw /tmp "$PWD" "${locks[@]}"
[[ $(stat -c '%d:%i' /tmp) == "$tmp_id" && -w /tmp ]]
[[ $(ulimit -Sc) == 0 && $(ulimit -Hc) == 0 ]]
files=(/dev/shm/*)
[[ ${#files[@]} == 4 ]]
for lock in "${locks[@]}"; do
    [[ -f "$lock" && ! -L "$lock" && -s "$lock" && -r "$lock" && -w "$lock" ]]
    [[ $(stat -c '%d:%i:%s:%h' "$lock") == "$1:56:1" ]]
    printf '%s same writable host device:inode=%s\n' "$lock" "$1"
    shift
done
python3 -IBS "$helper" lab-tmp-bind
seal=$1; case_seal=$2; shift 2
[[ $seal =~ ^[0-9a-f]{64}$ && $case_seal =~ ^[0-9a-f]{64}$ ]]
case_manifest="$lab/.scratch/T140/case-inputs.sha256"
[[ -f "$case_manifest" && ! -L "$case_manifest" ]]
printf '%s  %s\n' "$case_seal" "$case_manifest" | sha256sum --quiet --strict -c -
if [[ $# != 0 ]]; then
    fixture="$lab/.scratch/T121"
    frozen="$lab/probes/down_reuse/kernels"
    kernels="$lab/probes/down_handoff/kernels"
    campaign="$lab/.scratch/T140/authorized-down-reuse"
    [[ $# == 7 && $1 == "$binary" &&  $2 == 1 && $3 == "$fixture" &&
       $4 == "$frozen" && $5 == "$kernels" && $6 == 11x10 && $7 == --physical-authorized &&
       $PWD == "$campaign/r$2" && ${TT_METAL_CACHE:-} == "$PWD/cache/tt-metal" ]] || {
        echo 'Refused: namespace workload differs from the sealed down invocation' >&2; exit 2;
    }
    mount_pass="$lab/.scratch/T140/mount-approved-probe/passed"
    [[ -f "$mount_pass" && ! -L "$mount_pass" ]]
    read -r approved < "$mount_pass"
    [[ $approved == "$seal" ]]
    sha256sum --quiet --strict -c "$case_manifest"
    export DOWN_REUSE_NAMESPACE=T140-one-node-checked
else
    [[ $PWD == "$lab/.scratch/T140/mount-approved-probe" && ${TT_METAL_CACHE:-} == "$PWD/cache/tt-metal" ]]
    sha256sum --quiet --strict -c "$case_manifest"
fi
printf 'Mount check passed: read-only root, sole P150a node (PCIe index %s), shared locks, lab-backed /tmp, core limit zero\n' "$pci_id"
if [[ $# != 0 ]]; then exec "$@"; fi
