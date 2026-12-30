#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for arm in "$@"; do
    [[ $arm =~ ^[a-z0-9-]+$ && ! -e .scratch/T044/$arm.log ]]
    systemd-run --user --wait --collect --unit="basalt-t044-$arm" --working-directory="$PWD" \
      --property=RuntimeMaxSec=20min --property=MemoryMax=82G --property=MemorySwapMax=0 \
      --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=60 \
      --property="StandardOutput=append:$PWD/.scratch/T044/$arm.log" --property=StandardError=inherit \
      --setenv=PATH=/usr/bin:/opt/cuda/bin --setenv=LD_LIBRARY_PATH=/opt/cuda/lib64 \
      /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" "$PWD/.scratch/T042/venv/bin/python" -IB \
      "$PWD/scripts/basalt_decode.py" --desktop-active-control "$arm" || { tail -10 .scratch/T044/"$arm".log; exit 1; }
    grep 'RESULT' .scratch/T044/"$arm".log
    logs=(.scratch/T044/"$arm"/.cache/basalt/*/engine.log)
    [[ $(grep -c 'tokens = 0 reused' "${logs[0]}") == 1 ]]
    grep -E 'tokens = 0 reused|drafter on GPU|TIER final: .*lookups' "${logs[0]}"
done
