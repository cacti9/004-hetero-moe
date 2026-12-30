#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
for arm in health off on; do
  limit=15min
  if [[ $arm == health ]]; then limit=30s; fi
  root="$PWD/.scratch/T073"
  log="$root/$arm.log"
  [[ ! -e $log && ! -e $root/$arm ]]
  systemd-run --user --wait --collect --unit="basalt-t073-$arm" --working-directory="$PWD" \
    --property=RuntimeMaxSec="$limit" --property=MemoryMax=82G --property=MemorySwapMax=0 \
    --property=LimitCORE=0 --property=UMask=0077 --property=TimeoutStopSec=45 \
    --property="StandardOutput=append:$log" --property=StandardError=inherit \
    --setenv=PATH=/usr/bin:/opt/cuda/bin --setenv=LD_LIBRARY_PATH=/opt/cuda/lib64 \
    /usr/bin/flock -n "$PWD/.scratch/T042/download.lock" "$PWD/.scratch/T042/venv/bin/python" -IB \
    "$PWD/scripts/basalt_trace_v2.py" --desktop-active-control "$arm" || { tail -12 "$log"; exit 1; }
  grep -E 'RESULT|server exit|clean_close' "$log"
  [[ -f $root/$arm/passed ]]
done
python3 -IBS probes/ista_trace_v2/decode.py "$root/on/trace/ista-v2.bin" --timings "$root/on/first.jsonl" --timings "$root/on/second.jsonl" > "$root/summary.json"
grep -E 'server_counters_matched|windows|visits' "$root/summary.json"
