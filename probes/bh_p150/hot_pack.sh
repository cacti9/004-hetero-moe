#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
out=.scratch/T385
q=.scratch/T368/bh-gsq-tp4/src
mkdir -p "$out"
TMPDIR="$PWD/$out" g++ -std=c++20 -O3 -ffp-contract=off -fopenmp -I"$q" \
    probes/bh_p150/hot_pack.cpp "$q/bh_gsq_quant.cpp" -o "$out/hot_pack"
