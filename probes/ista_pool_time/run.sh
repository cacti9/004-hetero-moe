#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# == 2 && ( $1 == --test || $1 == --full ) ]] || { echo 'usage: run.sh --test|--full NEW_OUTPUT_ROOT' >&2; exit 2; }
mode=$1; root=$2
mkdir "$root" || { echo 'output root must not exist (parent must exist)' >&2; exit 1; }
root=$(realpath "$root")
mkdir -p .scratch/T281
flags=(-std=c++20 -O2 -I.scratch/T003/basalt/include -I.scratch/T041/build/generated)
libs=(-Wl,--start-group .scratch/T041/build/libkernels_cpu.a .scratch/T041/build/libggml_quants.a .scratch/T041/build/libplatform.a -Wl,--end-group -pthread -ldl)
c++ "${flags[@]}" probes/ista_pool_time/check.cpp "${libs[@]}" -o .scratch/T281/check
c++ "${flags[@]}" probes/ista_pool_time/timer.cpp "${libs[@]}" -o .scratch/T281/timer
{ date -Is; uname -a; lscpu; echo '--- task affinity ---'; taskset -pc $$; echo '--- NUMA policy ---'; if command -v numactl >/dev/null; then numactl --show 2>&1 || true; else echo 'numactl unavailable'; fi; echo '--- cgroup ---'; cat /proc/self/cgroup; for f in /sys/fs/cgroup/cpu.max /sys/fs/cgroup/cpu.stat /sys/fs/cgroup/memory.max /sys/fs/cgroup/cpuset.cpus.effective; do echo "--- $f"; cat "$f" 2>/dev/null || true; done; echo '--- load ---'; uptime; echo '--- CPU frequencies ---'; grep -m 32 'cpu MHz' /proc/cpuinfo || true; } > "$root/environment.txt"
# The independent T278 reference is required to pass before collecting timings.
systemd-run --user --wait --pipe --collect -p MemoryMax=2G -p MemorySwapMax=0 -p LimitCORE=0 -p RuntimeMaxSec=120 -p Nice=10 "$PWD/.scratch/T281/check" > "$root/check.log" 2>&1
if [[ $mode == --test ]]; then
 systemd-run --user --wait --pipe --collect -p MemoryMax=2G -p MemorySwapMax=0 -p LimitCORE=0 -p RuntimeMaxSec=120 -p Nice=10 "$PWD/.scratch/T281/timer" "$mode" "$root" > "$root/run.log" 2>&1
else
 # Lead should impose the desired resource/placement policy externally.
 "$PWD/.scratch/T281/timer" "$mode" "$root" > "$root/run.log" 2>&1
fi
