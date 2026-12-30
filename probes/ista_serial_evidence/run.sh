#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../.."
lab=$PWD/.scratch/T172
probe=probes/ista_serial_evidence
mkdir -p "$lab/tmp"
export TMPDIR="$lab/tmp"
sha256sum probes/ista_override_engine/t158.hpp probes/ista_override_serial/serial.hpp \
    probes/ista_receipts/{receipts,test_receipts}.py "$probe"/{mock.cpp,bridge.py,test_bridge.py,run.sh} > "$lab/source.sha256"
taskset -c 0 g++ -std=c++20 -Wall -Wextra -Werror -O1 -fsanitize=undefined -fno-sanitize-recover=all \
    -Iprobes/ista_override_serial -Iprobes/ista_override_engine "$probe/mock.cpp" -o "$lab/mock"
{
    taskset -c 0 python3 -EBS "$probe/test_bridge.py" -v
    taskset -c 0 python3 -EBS probes/ista_receipts/test_receipts.py -v
} 2>&1 | tee "$lab/tests.txt"
