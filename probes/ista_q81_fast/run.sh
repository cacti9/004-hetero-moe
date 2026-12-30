#!/bin/sh
set -eu
mkdir -p .scratch/T250
c++ -O3 -std=c++17 -march=native -ffp-contract=off -I .scratch/T003/basalt/include probes/ista_q81_fast/bench.cpp .scratch/T003/basalt/src/kernels/cpu/iq_avx512.cpp -o .scratch/T250/bench
cpu=$(awk '/Cpus_allowed_list/ {print $2}' /proc/self/status | cut -d, -f1 | cut -d- -f1)
taskset -c "$cpu" nice -n 10 .scratch/T250/bench
