#!/usr/bin/env bash
# One phase per invocation. No device checks or execution of linked SDK binaries.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
p=$PWD/probes/fp4_expert
out=$PWD/.scratch/T145
[[ $(realpath -m "$out") == "$out" ]]
mkdir -p "$out"
[[ $(stat -c %a "$out") == 700 && -O $out && ! -e $out/launch.sha256 && ! -e $out/case-inputs.sha256 ]]
export TMPDIR=$out OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
taskset -pc 2,3 $$ >/dev/null
cd "$out"
case $1 in
fixtures)
    tt=/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal
    [[ $(git --no-optional-locks -C "$tt" rev-parse HEAD) == cbd2992f8c73d2f440aa67626cb841eb1510b814 ]]
    git --no-optional-locks -C "$tt" diff --quiet HEAD -- tt_metal/impl/data_format tt_metal/api/tt-metalium/data_formats
    [[ ! -e 4 && ! -e 8 && ! -e mse ]]
    g++ -std=c++20 -O3 -march=native -shared -fPIC -Wl,-z,defs -I"$tt/tt_metal/api" -I"$tt/tt_metal/impl/data_format" "$p/../fp4_direct/host.cpp" -o host.so
    python3 -IB "$p/fixtures.py" > fixture.log
    for rows in 1 8 2 4; do
        file=fixture/input-r$rows.bf16
        cmp 4/$file mse/$file
        cmp 4/$file 8/$file
    done ;;
cpu)
    g++ -std=c++20 -O2 -Wall -Wextra -Werror -Wno-missing-field-initializers -pthread "$p/protocol_test.cpp" -o protocol-test
    ./protocol-test > protocol.log
    for bits in 4 8; do
        g++ -std=c++20 -O2 -Wall -Wextra -Werror -I"$p/mock" -DWEIGHT_BITS=$bits "$p/reader_test.cpp" -o "$bits/reader-test"
        "$bits/reader-test" >> protocol.log
    done
    for mode in 4 8 mse; do
        bits=${mode/mse/4}
        g++ -std=c++20 -O2 -Wall -Wextra -Werror -DWEIGHT_BITS=$bits -I"$out/$mode" "$p/host.cpp" -lcrypto -o "$mode/cpu"
        readelf -d "$mode/cpu" > "$mode/dynamic.log"
        if grep -E 'NEEDED.*(tt_|tt-|tracy)' "$mode/dynamic.log"; then exit 1; fi
        "$mode/cpu" --offline-check "$mode/fixture" > "$mode/oracle.log"
        for other in 4 8 mse; do
            if [[ $other != "$mode" ]]; then
                rc=0; "$mode/cpu" --offline-check "$other/fixture" > "$mode/reject-$other.log" 2>&1 || rc=$?
                [[ $rc == 1 ]]; grep -Eq '(wrong file size|SHA-256 mismatch).*gate.bfp' "$mode/reject-$other.log"
            fi
        done
    done ;;
link)
    python3 -IBS "$p/build.py" > build.log 2>&1
    for mode in 4 8 mse; do
        nm -C "$mode/link-only" > "$mode/symbols.log"
        for sym in build submit; do grep -q "expert::Backend::$sym()" "$mode/symbols.log"; done
    done ;;
*) exit 2 ;;
esac
