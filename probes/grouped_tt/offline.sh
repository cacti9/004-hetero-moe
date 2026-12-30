#!/bin/bash
# Build/syntax and API/lifecycle tests without accelerator nodes or PCI sysfs.
set -euo pipefail
export PATH=/usr/bin:/bin
umask 077
ulimit -c 0
lab=$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/../..")
cd "$lab"
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
out="$lab/.scratch/T013"
p="$lab/probes/grouped_tt"
[[ ! -L .scratch && ! -L "$out" ]]
mkdir -p "$out"
[[ $(realpath -e "$out") == "$out" ]]
work=$(mktemp -d "$out/offline.XXXXXXXX")
mkdir -p "$work"/{home,tmp,cache,locks,lock-mounts,guard/probes/grouped_tt,guard/.scratch/T013/physical}
cp "$p/run.sh" "$work/guard/probes/grouped_tt/"
dual="$lab/.scratch/coexistence-cb5r9zbz/dual-tt/tmp/umd_gDXKLg/cluster_descriptor.yaml"
solo="$lab/.scratch/T010/physical-lab-tmp/tmp/umd_qdCZxb/cluster_descriptor.yaml"
# Surrogate inode only: test the read-only lock directory + same-inode writable overlay.
name=TT_UMD_LOCK.OFFLINE_FIXTURE
: > "$work/locks/$name"
: > "$work/lock-mounts/$name"
lock_id=$(stat -Lc '%d:%i' "$work/locks/$name")
tmp_id=$(stat -Lc '%d:%i' "$work/tmp")

printf 'offline scratch: %s\n' "$work"
bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc --tmpfs /sys \
    --ro-bind "$work/lock-mounts" /dev/shm --bind "$work/locks/$name" "/dev/shm/$name" \
    --bind "$work" "$work" --bind "$work/tmp" /tmp --chdir "$work" --clearenv --setenv PATH "$PATH" \
    --setenv HOME "$work/home" --setenv TMPDIR "$work/tmp" --setenv XDG_CACHE_HOME "$work/cache" \
    --setenv CUDA_VISIBLE_DEVICES '' --setenv TTNN_CONFIG_PATH "$work/ttnn.json" --setenv TT_METAL_RUNTIME_ROOT "$tt" \
    bash -euc '
        work=$1; p=$2; tt=$3; name=$4; lock_id=$5; tmp_id=$6; shift 6
        [[ ! -e /dev/tenstorrent && ! -e /dev/nvidia0 && ! -e /dev/dri && ! -e /sys/bus/pci ]]
        [[ $(findmnt -n -o OPTIONS --target /) == ro,* && $(findmnt -n -o OPTIONS --target /dev/shm) == ro,* ]]
        [[ $(findmnt -n -o OPTIONS --target "/dev/shm/$name") == rw,* && -w /dev/shm/$name ]]
        [[ $(stat -Lc "%d:%i" "/dev/shm/$name") == "$lock_id" && $(stat -Lc "%d:%i" /tmp) == "$tmp_id" ]]
        echo "read-only root and lock directory, same-inode writable lock fixture and lab-backed /tmp verified"
        bash -n "$p/run.sh"; bash -n "$p/offline.sh"
        "$tt/python_env/bin/python" -B -c '\''import pathlib, sys; [compile(pathlib.Path(p).read_text(), p, "exec") for p in sys.argv[1:]]'\'' \
            "$p/probe.py" "$p/test_offline.py"
        echo "Python compilation and shell syntax passed"
        expect_rc() { local expected=$1 rc=0; shift; "$@" || rc=$?; [[ $rc == "$expected" ]]; }
        expect_rc 2 bash "$p/run.sh"
        expect_rc 2 bash "$p/run.sh" --authorized-once
        expect_rc 2 "$tt/python_env/bin/python" -B "$p/probe.py" --from-guarded-launcher
        expect_rc 1 bash "$work/guard/probes/grouped_tt/run.sh" --authorized-once --confirmed-idle-and-lock-writes
        [[ ! -e "$work/guard/.scratch/T013/physical/launch.log" ]]
        echo "No-consent, direct-worker, and existing one-shot claim guards passed before preflight"
        "$tt/python_env/bin/python" -B "$p/test_offline.py" "$@"
    ' _ "$work" "$p" "$tt" "$name" "$lock_id" "$tmp_id" "$dual" "$solo"
