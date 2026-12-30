#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
mkdir -p .scratch/T247
${CXX:-c++} -O2 -std=c++17 -mavx512f -mavx512bw -ffp-contract=off \
  -I .scratch/T003/basalt/include probes/ista_q81_vector/witness.cpp -o .scratch/T247/witness
.scratch/T247/witness
