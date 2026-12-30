#!/bin/sh
set -eu
mkdir -p .scratch/T264
python3 -c 'from pathlib import Path; p=Path("probes/ista_down32_switch/impl.hpp").read_text(); assert p.count("\"/down32.hpp\"")==1; Path(".scratch/T264/impl.hpp").write_text(p.replace("\"/down32.hpp\"","\"down32.hpp\""))'
cp probes/ista_down32_switch/switch.hpp .scratch/T264/switch.hpp
ulimit -v 1048576
taskset -c 0,1 nice -n 10 c++ -O2 -std=c++17 -march=native -ffp-contract=off -pthread -I.scratch/T264 -Iprobes/ista_down32 -I.scratch/T003/basalt/include probes/ista_down32_switch_test/test.cpp .scratch/T003/basalt/src/kernels/cpu/iq_avx512.cpp -o .scratch/T264/test
taskset -c 0,1 nice -n 10 python3 probes/ista_down32_switch_test/run.py
