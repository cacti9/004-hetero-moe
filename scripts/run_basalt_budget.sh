#!/usr/bin/env bash
# C007: one arm, bounded stock 5090-only run, no new attempt on the same path.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
[[ $# == 2 && $1 == --stock-solo && $2 =~ ^[ab][12]$ ]]
arm=$2
root=$PWD/.scratch/T186
[[ $(realpath -e "$root") == "$root" && -O $root && $(stat -c %a "$root") == 700 ]]
run=$root/$arm
[[ ! -e $run && ! -L $run && ! -e $run.log && ! -L $run.log ]]
mkdir -m 700 "$run"
( set -C; : > "$run.log" )
systemd-run --user --wait --collect --unit="basalt-budget-$arm" --working-directory="$run" \
  --property=RuntimeMaxSec=25min --property=MemoryMax=82G --property=MemorySwapMax=0 \
  --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=60 --property=KillMode=control-group \
  --property="StandardOutput=append:$run.log" --property=StandardError=inherit \
  /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" /usr/bin/flock -n "$PWD/.scratch/T050/download.lock" \
  /usr/bin/env -i HOME="$run" TMPDIR="$run" PATH=/usr/bin:/opt/cuda/bin LD_LIBRARY_PATH=/opt/cuda/lib64 LANG=C.UTF-8 \
  CUDA_VISIBLE_DEVICES=GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca CUDA_DEVICE_ORDER=PCI_BUS_ID \
  PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  "$PWD/.scratch/T042/venv/bin/python" -IB "$PWD/scripts/ista_budget_guard.py" --stock-solo "$arm"
[[ -s $run/complete.json ]]
grep -E '^(RESULT|server exit|TIER|validated clean arm)' "$run.log"
