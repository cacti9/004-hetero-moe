#!/usr/bin/env bash
# One T191 stock-only smoke cohort. Each CLI child has its own empty working directory.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
[[ $# == 1 && $1 == --stock-pilot ]]
root=$PWD/.scratch/T201
[[ ! -L $root && $(realpath -e "$root") == "$root" && -O $root && $(stat -c %a "$root") == 700 ]]
run=$root/cohort
mkdir -m 700 "$run"
( set -C; : > "$run.log" )
systemctl --user is-active qwen-asr.service
# T042 is exclusive across all lab engine experiments. T199 also takes SH on T050.
systemd-run --user --wait --collect --unit=basalt-stock-pilot --working-directory="$run" \
  --property=RuntimeMaxSec=25min --property=MemoryMax=82G --property=MemorySwapMax=0 \
  --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=60 --property=KillMode=control-group \
  --property="StandardOutput=append:$run.log" --property=StandardError=inherit \
  /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" /usr/bin/flock -sn "$PWD/.scratch/T050/download.lock" \
  /usr/bin/env -i HOME="$run" TMPDIR="$run" PATH=/usr/bin:/opt/cuda/bin LD_LIBRARY_PATH=/opt/cuda/lib64 LANG=C.UTF-8 \
  CUDA_VISIBLE_DEVICES=GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca CUDA_DEVICE_ORDER=PCI_BUS_ID \
  PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  "$PWD/.scratch/T042/venv/bin/python" -IB "$PWD/scripts/ista_pilot_guard.py" --stock-pilot
systemctl --user is-active qwen-asr.service
[[ -s $run/complete.json ]]
grep -E '^(validated process|complete pilot)' "$run.log"
