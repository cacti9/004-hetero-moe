#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p .scratch/T299
${CXX:-c++} -std=c++17 -Wall -Wextra -Werror -pedantic -D_GLIBCXX_ASSERTIONS -fsanitize=undefined -fno-sanitize-recover=all -O1 probes/ista_variable_caps/test.cpp -o .scratch/T299/test
.scratch/T299/test | tee .scratch/T299/results.txt
