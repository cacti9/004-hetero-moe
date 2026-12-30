#!/bin/sh
set -eu
mkdir -p .scratch/T269
ulimit -v 1048576
taskset -c 0,1 nice -n 10 c++ -O2 -std=c++17 -march=native -ffp-contract=off -pthread -Iprobes/ista_down32_checked -Iprobes/ista_down32 -I.scratch/T003/basalt/include probes/ista_down32_checked_test/test.cpp .scratch/T003/basalt/src/kernels/cpu/iq_avx512.cpp -o .scratch/T269/test
taskset -c 0,1 nice -n 10 python3 probes/ista_down32_checked_test/run.py
