#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
mkdir -p .scratch/T100
export TMPDIR="$PWD/.scratch/T100" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=3 MKL_NUM_THREADS=3 BLIS_NUM_THREADS=3
if [[ ${1:-} != inner ]]; then exec nice -n 10 taskset -c 2,3,4 bash probes/ista_precision/offline.sh inner "${1:-test}"; fi
tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
[[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
git --no-optional-locks -C "$tt" diff --quiet HEAD -- tt_metal/impl/data_format tt_metal/api/tt-metalium/data_formats
g++ -std=c++20 -O3 -march=native -shared -fPIC -Wl,-z,defs -I"$tt/tt_metal/api" -I"$tt/tt_metal/impl/data_format" -I.scratch/T003/basalt/include probes/ista_precision/convert.cpp -o .scratch/T100/convert.so
exec python3 -IB probes/ista_precision/screen.py "$2"
