#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
[[ $# == 2 && $1 =~ ^--serve(364|365|366|367)$ && $2 =~ ^[0-9a-f]{64}$ ]]
root=.scratch/T${1: -3}
[[ -O $root && $(realpath -e "$root") == "$PWD/$root" && $(stat -c %a "$root") == 700 ]]
[[ ! -e $root/live && ! -e $root/postflight.json && ! -e $root/exit0 ]]
if [[ $1 != --serve364 ]]; then
    prev=.scratch/T$(( ${1: -3} - 1 ))
    [[ -s $prev/live/complete.json && -s $prev/exit0 ]]
    sha256sum -c --quiet "$prev/exit0"
fi
manifest=$root/launch.sha256
[[ $(sha256sum "$manifest") == "$2  $manifest" ]]
sha256sum -c --quiet "$manifest"
.scratch/T042/venv/bin/python -IB scripts/serial_envelope.py "$1" "$2"
( set -C; sha256sum "$root/live/complete.json" > "$root/exit0" )
