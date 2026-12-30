#!/bin/bash
# 'cpu' builds/runs only quant + mocks. 'host' compiles the N2 front end only.
# Default 'link' requires freshly built T482 objects. NEVER runs nano_kat.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export TMPDIR="$PWD"
root=$(cd ../.. && pwd -P)
bh=../T481/bh/src
flags=(-std=gnu++20 -O2 -Wall -Wextra -Werror -Wno-unused-parameter -ffp-contract=off -I"$bh")
cxx=${CXX:-g++}
case ${1:-link} in
    cpu)
        "$cxx" "${flags[@]}" -DCPU_ONLY nano_kat.cpp "$bh/bh_gsq_quant.cpp" -o nano_cpu
        ./nano_cpu
        exit;;
    link|host) ;;
    *) echo 'usage: build.sh [cpu|host|link]' >&2; exit 2;;
esac
"$cxx" "${flags[@]}" -DP150_DUAL -I../T482 -I../../probes/bh_p150 \
    "-DLOCK21=\"$HOME/ResourceVol/p150-serving/device.lock\"" \
    "-DLEGACY21=\"$root/.scratch/T368/device.lock\"" -c nano_kat.cpp -o nano_kat.o
if [[ ${1:-link} == link ]]; then
    "$cxx" nano_kat.o ../T482/{device,quant,firmware}.o -pthread -o nano_kat
    sha256sum nano_kat
fi
