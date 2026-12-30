#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
arm=$1
task=T046
if [[ $arm =~ ^ista[0-9]+$ ]]; then task=T050; fi
if [[ $arm =~ ^batch[0-9]+$ ]]; then task=T051; fi
if [[ $arm =~ ^(solo|peer)[0-9]+$ ]]; then task=T055; fi
[[ $arm =~ ^(warm|ista|batch|solo|peer)[0-9]+$ && ! -e .scratch/$task/$arm.log ]]
systemd-run --user --wait --collect --unit="basalt-${task,,}-$arm" --working-directory="$PWD" \
  --property=RuntimeMaxSec=30min --property=MemoryMax=82G --property=MemorySwapMax=0 \
  --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=60 \
  --property="StandardOutput=append:$PWD/.scratch/$task/$arm.log" --property=StandardError=inherit \
  --setenv=PATH=/usr/bin:/opt/cuda/bin --setenv=LD_LIBRARY_PATH=/opt/cuda/lib64 \
  /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" "$PWD/.scratch/T042/venv/bin/python" -IB \
  "$PWD/scripts/basalt_warm.py" --desktop-active-control "$arm" || { tail -9 .scratch/$task/"$arm".log; exit 1; }
grep 'RESULT\|server exit' .scratch/$task/"$arm".log
grep -E 'drafter on GPU|TIER final:|RAM expert tier .*loaded' .scratch/$task/"$arm"/.cache/basalt/*/engine.log
