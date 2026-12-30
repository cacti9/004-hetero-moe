#!/bin/sh
set -eu
mkdir -p .scratch/T254
c++ -O3 -std=c++17 -march=native -ffp-contract=off -I .scratch/T003/basalt/include probes/ista_down32/bench.cpp .scratch/T003/basalt/src/kernels/cpu/iq_avx512.cpp -o .scratch/T254/bench
taskset -c 1 nice -n 10 .scratch/T254/bench | tee .scratch/T254/results.txt
