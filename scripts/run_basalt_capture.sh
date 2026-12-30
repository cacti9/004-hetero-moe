#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
root="$PWD/.scratch/T097"
mkdir -m700 "$root"
for arm in health off on; do
  limit=8min
  if [[ $arm == health ]]; then limit=30s; fi
  log="$root/$arm.log"
  [[ ! -e $log && ! -e $root/$arm ]]
  systemd-run --user --wait --collect --unit="basalt-t097-$arm" --working-directory="$PWD" \
    --property=RuntimeMaxSec="$limit" --property=MemoryMax=82G --property=MemorySwapMax=0 \
    --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=45 \
    --property="StandardOutput=append:$log" --property=StandardError=inherit \
    --setenv=PATH=/usr/bin:/opt/cuda/bin --setenv=LD_LIBRARY_PATH=/opt/cuda/lib64 \
    /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" "$PWD/.scratch/T042/venv/bin/python" -IB \
    "$PWD/scripts/basalt_capture.py" --desktop-active-control "$arm"
  grep -E 'RESULT|server exit|clean_close' "$log"
  [[ -f $root/$arm/passed ]]
done
python3 -IBS probes/ista_capture/decode.py "$root/on/capture/ista-anchors-v1.bin" | tee "$root/summary.json"
test -s "$root/off/response.txt"
cmp -s "$root/off/response.txt" "$root/on/response.txt" || { echo 'response mismatch'; exit 1; }
echo 'Matched greedy response and valid framing; numerical replay still required'
