#!/usr/bin/env bash
# T366. Local-only one-shot CPU build. No physical byte-copy fallback on clone failure.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
root=$PWD/.scratch/T366
manifest=$root/build.sha256
[[ $# == 2 && $1 == --build366 && $2 =~ ^[a-f0-9]{64}$ ]]
[[ -O $root && $(realpath -e "$root") == "$root" && $(stat -c %a "$root") == 700 ]]
[[ ! -e $root/artifact && ! -e $root/candidate-build.json && ! -e $root/build-exit0 ]]
[[ $(sha256sum "$manifest") == "$2  $manifest" ]]
sha256sum -c --quiet "$manifest"
( set -C; : > "$root/build.log" )
systemd-run --user --wait --collect --unit=engram366 --working-directory="$PWD" \
  --property=RuntimeMaxSec=45min --property=MemoryMax=8G --property=MemorySwapMax=0 \
  --property=CPUQuota=150% --property=Nice=10 --property=IOSchedulingClass=idle \
  --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=45 --property=KillMode=control-group \
  --property="StandardOutput=append:$root/build.log" --property=StandardError=inherit \
  /usr/bin/env -i PATH=/usr/bin:/bin LANG=C OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HOME="$root" TMPDIR="$root" \
  /usr/bin/taskset -c 0,1 /usr/bin/python3 -IB probes/engine_a/build_q6.py "$1" "$2"
sha256sum -c --quiet "$manifest"
[[ -s $root/candidate-build.json && -s $root/artifact/ISTA-1214-IQ1_M-Engram-Q6_K.basalt ]]
( set -C; sha256sum .scratch/T366/{candidate-build.json,build.log,build.sha256} > "$root/build-exit0" )
grep -E '^verified (parent|stage)|^shared' "$root/build.log"
