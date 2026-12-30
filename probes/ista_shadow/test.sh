#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $PWD == /lab && -f logs/shadow.ok ]]
sha256sum -c logs/inputs.sha256
sha256sum -c logs/shadow.sha256
cmp /probe/ista_shadow.hpp src/include/basalt/core/ista_shadow.hpp
git -C src diff --check
grep -q sm_120 logs/shadow.cubins
grep -q sm_89 logs/shadow.cubins
base=$(mktemp -d /lab/mock.XXXXXX)
cd "$base"
g++ -std=c++20 -Wall -Wextra -Werror -O1 -g -fsanitize=undefined -fno-sanitize-recover=all \
    -I/lab/src/include /probe/mock.cpp -o mock
./mock compare
mkdir disabled good bad unsafe
export BASALT_ISTA_TRACE_DIR=$base/disabled
./mock off
BASALT_ISTA_SHADOW=1 ./mock off
export BASALT_ISTA_SHADOW=synthetic-v1
./mock multi
[[ -z $(ls -A disabled) ]]
chmod 0755 unsafe
BASALT_ISTA_TRACE_DIR=$base/unsafe ./mock off
ln -s disabled link
BASALT_ISTA_TRACE_DIR=$base/link ./mock off
BASALT_ISTA_TRACE_DIR=disabled ./mock off
[[ -z $(ls -A unsafe) && -z $(ls -A disabled) ]]
export BASALT_ISTA_TRACE_DIR=$base/good
./mock good
sha256sum good/ista-shadow.bin > saved
./mock off
sha256sum -c saved
BASALT_ISTA_TRACE_DIR=$base/bad ./mock bad
python3 -IBS /probe/tests.py
python3 -IBS /probe/analyze.py good/ista-shadow.bin
sha256sum /probe/{test.sh,tests.py,mock.cpp,analyze.py} > /lab/logs/test-inputs.sha256
touch /lab/logs/test.ok
echo 'T094 host checks passed'
