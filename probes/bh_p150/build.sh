#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
lab=$PWD; work=$lab/.scratch/T368; src=$lab/probes/bh_p150
mkdir -p "$work"
export SFPI_BIN=$HOME/ResourceVol/repos/FROM-GITHUB/tenstorrent/.venv/lib/python3.12/site-packages/ttnn/runtime/sfpi/compiler/bin
export TMPDIR=$work
printf '%s  %s\n' 7dd8e720f2d97f17ebcf6f58af33d384414b38f78f5f142b150777a3861a809a .scratch/qb2/bh-gsq-tp4-m9.tar.gz | sha256sum -c -
if ! [[ -d $work/bh-gsq-tp4 ]]; then
    tar --no-same-owner --no-same-permissions -xzf .scratch/qb2/bh-gsq-tp4-m9.tar.gz -C "$work"
    patch -p1 -d "$work/bh-gsq-tp4" < "$src/p150.patch"
fi
cd "$work/bh-gsq-tp4"
if ! grep -q 'bool dma_enabled' src/bh_gsq_device.h; then
    patch -p1 < "$src/transport.patch"
fi
printf '%s  %s\n' 08916e19aeadf9bc1db49dc82538e951632a1bb7224c7931b05619e518e78c85 src/bh_gsq_device.h 5dde5aa848f6bd36e90ec96962b9bea66a8cca4963cdd41988a41bd79852e650 src/bh_gsq_device.cpp | sha256sum -c -
make build/brisc_bh_gsq.inc check
flags=(-std=gnu++20 -O3 -march=x86-64-v4 -ffp-contract=off -Isrc -Ibuild -Wall -Wextra -Wno-unused-parameter)
for unit in src/bh_gsq_{device,quant}.cpp "$src"/{main,decode,prefill,bh_peer,peer_test}.cpp; do
    obj=build/$(basename "${unit%.cpp}").o
    if [[ ! -e $obj || $obj -ot $unit || $obj -ot $src/quarter.hpp || $obj -ot $src/bh_peer.hpp || $obj -ot build/brisc_bh_gsq.inc ]] || [[ -n $(find src -name '*.h' -newer "$obj" -print -quit) ]]; then
        g++ "${flags[@]}" -c "$unit" -o "$obj"
    fi
done
g++ -pthread build/{bh_gsq_device,bh_gsq_quant,main,decode,prefill,bh_peer,peer_test}.o -o "$work/p150"
sha256sum build/brisc_bh_gsq.bin "$work/p150"
