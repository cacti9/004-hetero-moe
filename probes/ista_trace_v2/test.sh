#!/usr/bin/env bash
set -euo pipefail
[[ $PWD == /lab && $HOME == /lab/home && -f logs/trace.ok ]]
sha256sum -c logs/inputs.sha256
sha256sum -c logs/trace.sha256
cmp /probe/ista_trace.hpp src/include/basalt/core/ista_trace.hpp
cmp logs/stock.flags logs/trace.flags
grep -q 'sm_120' logs/trace.cubins
grep -q 'sm_89' logs/trace.cubins
for binary in stage/bin/basalt stage/bin/basalt-vision; do
    ldd "$binary" > "logs/$(basename "$binary").ldd"
    ! grep -q 'not found' "logs/$(basename "$binary").ldd" || exit 1
done
echo '50415cf2fe61fe6e24a82db4db6eb24b2e9d0d1ed359f391d29b32ec12f0581e  /v1.hpp' | sha256sum -c -
g++ -std=c++20 -O2 -Wall -Wextra -Werror /probe/regression.cpp -o regression
g++ -std=c++20 -O2 -Wall -Wextra -Werror /probe/mock.cpp -o mock
python3 -IBS /probe/tests.py
printf 'PASS: checks, CLI surface, CUDA architectures, and host tests\n'
touch logs/test.ok
