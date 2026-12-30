#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
mkdir -p .scratch/T311
printf '%s  %s\n' 4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4 .scratch/T041/data/profiles/deepseek41-40x384.prof 31ed2bfcd9c02d9c5f3c4877f6e4ca5c4f3b6918960eab3f0ea5a8536cd71268 probes/ista_variable_overlay/checks.inc 68d713b58bbc98af4a709c1415c9323b0faa15e754bda91575e60e2a5621851a probes/ista_variable_caps/caps.hpp | sha256sum -c
ulimit -v 1048576
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
export OMP_NUM_THREADS=1
timeout 120 taskset -c "$cpu" nice -n 10 ionice -c 3 c++ -std=c++17 -O1 -g -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all -D_GLIBCXX_ASSERTIONS probes/ista_variable_faults/test.cpp -o .scratch/T311/test
timeout 120 taskset -c "$cpu" nice -n 10 ionice -c 3 .scratch/T311/test .scratch/T041/data/profiles/deepseek41-40x384.prof > .scratch/T311/results.txt 2>&1
printf 'Results: .scratch/T311/results.txt\n'
