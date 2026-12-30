#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
[[ $# == 2 && $1 == --compare-l0 && $2 =~ ^[0-9a-f]{64}$ ]]
manifest=.scratch/T214/launch.sha256
[[ $(sha256sum "$manifest") == "$2  $manifest" ]]
sha256sum -c --quiet "$manifest"
exec .scratch/T042/venv/bin/python -IB scripts/serial_envelope.py --compare-l0 "$2"
