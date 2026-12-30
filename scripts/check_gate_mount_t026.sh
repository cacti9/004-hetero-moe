#!/usr/bin/env bash
# Verify the actual per-run mount namespace before touching hardware.
set -euo pipefail
pci_id=$1; node_id=$2; tmp_id=$3; helper=$4; shift 4
[[ $pci_id =~ ^(0|[1-9][0-9]{0,8})$ ]]
shopt -s nullglob dotglob
nodes=(/dev/tenstorrent/*)
[[ ${#nodes[@]} == 1 && ${nodes[0]} == "/dev/tenstorrent/$pci_id" ]]
policy=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/gate_policy_t026.py")
python3 -IB "$policy" bound-node "$pci_id" "$node_id"
locks=(/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_"${pci_id}"_PCIe)
[[ ! -e /dev/dri && ! -e /dev/nvidia0 && ! -e /dev/kfd && ! -e /dev/vfio ]]
# statvfs reports the effective mount even when Bubblewrap stacks two mounts
# on /tmp or /dev/shm; findmnt -T can print the hidden mount as well.
python3 -IB -c '
import os, sys
for path in sys.argv[1:]:
    expected_ro = path in ("/", "/dev/shm")
    actual_ro = bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    if actual_ro != expected_ro:
        sys.exit(f"unexpected mount flags for {path}: read-only={actual_ro}")
' / /dev/shm /tmp "${locks[@]}"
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
python3 -B "$helper" lab-tmp-bind
printf 'Mount check passed: read-only root, sole P150a node (PCIe index %s), shared locks, lab-backed /tmp, core limit zero\n' "$pci_id"
if [[ $# != 0 ]]; then exec "$@"; fi
