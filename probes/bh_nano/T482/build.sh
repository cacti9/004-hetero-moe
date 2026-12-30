#!/bin/bash
# Offline only. After T481's `make -C .scratch/T481/bh firmware` run:
#   bash .scratch/T482/build.sh
#   g++ -std=c++20 -DP150_DUAL -I.scratch/T482 -I.scratch/T481/bh/src \
#       your_main.cpp .scratch/T482/{device,quant,firmware}.o -pthread -o your_binary
# For a serial9.hpp include add -Iprobes/bh_p150. Do not run device binaries offline.
set -euo pipefail
cd "$(dirname "$0")"
bh=../T481/bh
work=$(mktemp -d .compile.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
flags=(-std=gnu++20 -DP150_DUAL -I"$bh/src" -I../../probes/bh_p150 -O2 -ffp-contract=off -Wall -Wextra -Werror -Wno-unused-parameter -fPIC)
cxx=${CXX:-g++}
case ${1:-all} in
 test)
    "$cxx" "${flags[@]}" test.cpp -o "$work/test"
    "$work/test"
    exit;;
 all|host) ;;
 *) echo 'usage: build.sh [all|host|test]' >&2; exit 2;;
esac
"$cxx" "${flags[@]}" -c "$bh/src/bh_gsq_device.cpp" -o "$work/device.o"
"$cxx" "${flags[@]}" -c "$bh/src/bh_gsq_quant.cpp" -o "$work/quant.o"
if [[ ${1:-all} == all ]]; then
    make -q -C "$bh" build/brisc_bh_gsq.inc || { echo 'Need fresh T481 make firmware first' >&2; exit 1; }
    "$cxx" "${flags[@]}" -I"$bh/build" -c firmware.cpp -o "$work/firmware.o"
    # Verify linkage only, never execute this shared object.
    "$cxx" -shared -Wl,-z,defs "$work"/*.o -pthread -o "$work/link-check.so"
fi
mv "$work"/*.o .
