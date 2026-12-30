#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
[[ $# == 2 && $2 =~ ^[0-9a-f]{64}$ ]]
case $1 in
    --panel-stock) manifest=.scratch/T228/launch.sha256 ;;
    --panel-l0) manifest=.scratch/T231/launch.sha256 ;;
    --slots-r1) manifest=.scratch/T242/r1/launch.sha256 ;;
    --slots-r2) manifest=.scratch/T242/r2/launch.sha256
        [[ -f .scratch/T242/r1/panel/complete.json && -f .scratch/T242/r1/exit-zero ]]
        cmp .scratch/T242/r1/launch.sha256 "$manifest" ;;
    --down32-r1) manifest=.scratch/T272/r1/launch.sha256 ;;
    --down32-r2) manifest=.scratch/T272/r2/launch.sha256
        [[ -f .scratch/T272/r1/panel/complete.json && -f .scratch/T272/r1/exit-zero ]]
        cmp .scratch/T272/r1/launch.sha256 "$manifest" ;;
    *) exit 2 ;;
esac
[[ $(sha256sum "$manifest") == "$2  $manifest" ]]
sha256sum -c --quiet "$manifest"
exec .scratch/T042/venv/bin/python -IB scripts/serial_envelope.py "$1" "$2"
