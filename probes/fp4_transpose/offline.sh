#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
out=$PWD/.scratch/T184
[[ $(realpath -m "$out") == "$out" ]]
mkdir -p "$out"
[[ -O $out && $(stat -c %a "$out") == 700 ]]
export TMPDIR=$out
taskset -c 2 g++ -std=c++20 -O2 -Wall -Wextra -Werror -ffp-contract=off probes/fp4_transpose/proof.cpp -o "$out/proof"
taskset -c 2 timeout 45 "$out/proof" > "$out/proof.log"
