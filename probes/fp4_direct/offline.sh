#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
mkdir -p .scratch/T138
export TMPDIR="$PWD/.scratch/T138" OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=1 MKL_NUM_THREADS=2 BLIS_NUM_THREADS=2
if [[ ${1:-} != inner ]]; then exec nice -n 10 taskset -c 2,3 bash probes/fp4_direct/offline.sh inner "${1:-test}"; fi
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
[[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
git --no-optional-locks -C "$tt" diff --quiet HEAD -- tt_metal/impl/data_format tt_metal/api/tt-metalium/data_formats
g++ -std=c++20 -O3 -march=native -shared -fPIC -Wl,-z,defs -I"$tt/tt_metal/api" -I"$tt/tt_metal/impl/data_format" probes/fp4_direct/host.cpp -o .scratch/T138/host.so
exec python3 -IB probes/fp4_direct/study.py "$2"
