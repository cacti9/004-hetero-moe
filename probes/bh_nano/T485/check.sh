#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TMPDIR=$PWD
src=overlay/src/models/mistral5
base=../T003/basalt
trap 'rm -f mock/check' EXIT
g++ -std=c++20 -Wall -Wextra -Werror -O2 -Imock -I"$src" -I../T490 mock/check.cpp -o mock/check
mock/check
mock/check start
for mode in capture launch sync_in sync_out copy_in copy_out mtp bad_id bad_sum nan peer output stop; do
    rc=0; mock/check "$mode" || rc=$?
    if [[ $rc != 1 ]]; then echo "unexpected status $rc in $mode" >&2; exit 1; fi
done
echo 'CPU mock: startup, poison, shutdown, capture, transfer and router guards PASS'
# Host C++ parse only. No CUDA object links or executable runs.
for f in "$src"/*.cpp; do
    echo "-fsyntax-only: $f"
    g++ -fsyntax-only -DBASALT_CUDA_CC=120 -DBASALT_NVTX=1 -Ioverlay/src -I../T490 \
        -I"$base/src" -I"$base/include" -isystem /opt/cuda/targets/x86_64-linux/include \
        -isystem /opt/cuda/targets/x86_64-linux/include/cccl -std=c++20 -Wall -Wextra -Werror "$f"
done
