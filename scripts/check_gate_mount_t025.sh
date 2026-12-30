#!/usr/bin/env bash
# Verify the actual per-run mount namespace before touching hardware (or offline sandbox check).
set -euo pipefail
if [[ ${1:-} == --offline-sandbox ]]; then
    tmp_id=$2; helper=$3
    [[ ! -e /dev/tenstorrent && ! -e /dev/dri && ! -e /dev/nvidia0 && ! -e /dev/kfd && ! -e /dev/vfio ]]
    python3 -B -c '
import os, sys
for path in sys.argv[1:]:
    expected_ro = path == "/"
    actual_ro = bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    if actual_ro != expected_ro:
        sys.exit(f"unexpected mount flags for {path}: read-only={actual_ro}")
' / /tmp
    [[ $(stat -c '%d:%i' /tmp) == "$tmp_id" && -w /tmp ]]
    [[ $(ulimit -Sc) == 0 && $(ulimit -Hc) == 0 ]]
    python3 -B "$helper" lab-tmp-bind
    echo 'Offline sandbox mount check passed: read-only root, no accelerator nodes, lab-backed /tmp, core limit zero'
    exit 0
fi

node_id=$1; tmp_id=$2; helper=$3; shift 3
shopt -s nullglob
nodes=(/dev/tenstorrent/*)
[[ ${#nodes[@]} == 1 && ${nodes[0]} == /dev/tenstorrent/0 && -c ${nodes[0]} ]]
[[ $(stat -c '%d:%i:%t:%T' "${nodes[0]}") == "$node_id" ]]
[[ ! -e /dev/dri && ! -e /dev/nvidia0 && ! -e /dev/kfd && ! -e /dev/vfio ]]
# statvfs reports the effective mount even when Bubblewrap stacks two mounts
# on /tmp or /dev/shm; findmnt -T can print the hidden mount as well.
python3 -B -c '
import os, sys
for path in sys.argv[1:]:
    expected_ro = path in ("/", "/dev/shm")
    actual_ro = bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    if actual_ro != expected_ro:
        sys.exit(f"unexpected mount flags for {path}: read-only={actual_ro}")
' / /dev/shm /tmp /dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe
[[ $(stat -c '%d:%i' /tmp) == "$tmp_id" && -w /tmp ]]
[[ $(ulimit -Sc) == 0 && $(ulimit -Hc) == 0 ]]
files=(/dev/shm/*)
[[ ${#files[@]} == 4 ]]
for lock in /dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_0_PCIe; do
    [[ $(stat -c '%d:%i' "$lock") == "$1" && -w "$lock" ]]
    printf '%s same writable host device:inode=%s\n' "$lock" "$1"
    shift
done
python3 -B "$helper" lab-tmp-bind
echo 'Mount check passed: read-only root, sole P150a node, shared locks, lab-backed /tmp, core limit zero'
if [[ $# != 0 ]]; then exec "$@"; fi
