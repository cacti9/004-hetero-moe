#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
[[ $# == 1 && $1 == --stock-repeat ]]
root=$PWD/.scratch/T211
[[ ! -L $root && $(realpath -e "$root") == "$root" && -O $root && $(stat -c %a "$root") == 700 ]]
run=$root/repeat
mkdir -m 700 "$run"
( set -C; : > "$run.log" )
systemctl --user is-active qwen-asr.service
systemd-run --user --wait --collect --unit=basalt-loss-stock --working-directory="$run" \
  --property=RuntimeMaxSec=14min --property=MemoryMax=82G --property=MemorySwapMax=0 \
  --property=LimitCORE=0 --property=LimitFSIZE=214604800 --property=UMask=0077 --property=TimeoutStopSec=60 --property=KillMode=control-group \
  --property="StandardOutput=append:$run.log" --property=StandardError=inherit \
  /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" /usr/bin/flock -sn "$PWD/.scratch/T050/download.lock" \
  /usr/bin/env -i HOME="$run" TMPDIR="$run" PATH=/usr/bin:/opt/cuda/bin LD_LIBRARY_PATH=/opt/cuda/lib64 LANG=C.UTF-8 \
  CUDA_VISIBLE_DEVICES=GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca CUDA_DEVICE_ORDER=PCI_BUS_ID \
  OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  "$PWD/.scratch/T042/venv/bin/python" -IB "$PWD/scripts/ista_loss_guard.py" --stock-repeat
systemctl --user is-active qwen-asr.service
[[ -s $run/complete.json ]]
grep -E '^(validated serial|complete serial)' "$run.log"
