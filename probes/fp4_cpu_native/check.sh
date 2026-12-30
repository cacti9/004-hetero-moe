set -euo pipefail
mapfile -t syms < <(nm -u native_expert.cpp.o | awk '/mxfp4_.*_rows/{print $2}')
[[ ${#syms[@]} == 4 ]]
wrap=()
for sym in "${syms[@]}"; do wrap+=("-Wl,--wrap=$sym"); done
g++ -std=c++20 -I/src/include -O3 -Wall -Wextra -Werror -ffp-contract=off -mfma /probe/check.cpp *.o "${wrap[@]}" -Wl,--gc-sections,-Map=check.map -o check
readelf -d check | grep NEEDED
python3 -IB /probe/fixture.py | ./check
