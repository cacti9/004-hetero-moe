#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
root=$PWD/.scratch/T294
[[ $(sha256sum "$root/build.sha256" | cut -d' ' -f1) == 502f33af14b1d86a347dfe22979c14da2408ad523147b8346eb310879ad638e5 ]]
[[ $(< /sys/devices/system/cpu/cpu31/topology/thread_siblings_list) == 15,31 ]]
awk '{r=$4;for(i=6;i<=NF;i++)r+=$i;if(r>48||NF!=$5+5||$1!=NR-1||$5<1)exit 1}END{if(NR!=512)exit 1}' .scratch/T287/shapes.txt
sha256sum --quiet -c "$root/build.sha256"
if [[ ${1-} != --inside ]]; then
  [[ $# == 0 ]]
  mkdir "$root/data"
  exec systemd-run --user --collect --pipe --wait --unit=pool-t294 --working-directory="$PWD" \
    -p MemoryMax=2G -p MemorySwapMax=0 -p LimitCORE=0 -p RuntimeMaxSec=180 -p Nice=10 -p UMask=0077 \
    /usr/bin/taskset -c 0-15 /usr/bin/bash -p "$PWD/probes/ista_pool_ipc/measure.sh" --inside
fi
cg=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)
[[ ${cg##*/} == pool-t294.service && $(<"$cg/memory.max") == 2147483648 && $(<"$cg/memory.swap.max") == 0 ]]
[[ -z $(ls -A "$root/data") ]]
collect() {
  date -Is; uptime; taskset -pc $$
  grep -E '^cpu MHz' /proc/cpuinfo
  grep . "$cg"/{cpu.stat,memory.events,memory.peak,memory.swap.peak}
  local dir=$cg
  while [[ $dir != /sys/fs ]]; do
    for stat in cpu.max cpuset.cpus.effective; do
      if [[ -r $dir/$stat ]]; then grep . "$dir/$stat"; fi
    done
    dir=${dir%/*}
  done
  if [[ -r /sys/class/hwmon/hwmon0/name ]]; then
    for f in /sys/class/hwmon/hwmon*/name; do
      if [[ $(<"$f") == k10temp ]]; then grep . "${f%/*}"/temp*_input; fi
    done
  fi
}
lscpu >"$root/topology"
.scratch/T281/check >"$root/reference"
grep -q '^PASS:' "$root/reference"
collect >"$root/pre"
.scratch/T294/timer --full .scratch/T287/shapes.txt "$root/data"
collect >"$root/post"
sha256sum --quiet -c "$root/build.sha256"
[[ $(<"$cg/memory.swap.peak") == 0 ]]
awk '$1 ~ /^(high|max|oom|oom_kill)$/ && $2 != 0 {exit 1}' "$cg/memory.events"
grep -qx 'status=PASS' "$root/data/metadata.txt"
[[ $(wc -l < "$root/data/raw.csv") == 3169 ]]
sha256sum "$root"/data/* > "$root/raw.sha256"
