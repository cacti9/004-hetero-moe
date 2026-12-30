#!/usr/bin/env bash
set -euo pipefail
[[ $PWD == /lab/work ]]
ulimit -c 0
ulimit -v 4194304
src=src/models/deepseek41
units=(session session_step session_batch session_state session_prompt session_decode ops_kernels_attn ops_kernels_routed)
flags=(-std=c++20 -Iinclude -Isrc -Isrc/program/tokenizer -isystem /opt/cuda/include -DNDEBUG)
# Preprocess unpatched and disabled with the same filenames, ignoring only
# line directives and whitespace-only lines. Then compile the enabled objects.
preprocess() {
    g++ "${flags[@]}" -E -P "$src/$1.cpp" | grep -v '^[[:space:]]*$' | sha256sum
}
for u in "${units[@]}"; do preprocess "$u" > "/lab/out/$u.pin"; done
git apply --check /probe/engine.patch
git apply /probe/engine.patch
cp /probe/{t158,provider}.hpp "$src/"
for u in "${units[@]}"; do
    echo "checking $u"
    preprocess "$u" | cmp - "/lab/out/$u.pin"
    g++ "${flags[@]}" -DBASALT_T158=2 -O1 -c "$src/$u.cpp" -o "/lab/out/$u.o"
done
nvcc -arch=sm_120 --threads 1 -std=c++20 -Iinclude -Isrc -c "$src/ops.cu" -o /lab/out/ops.cu.o
sha256sum /probe/{engine.patch,provider.hpp,t158.hpp} /lab/out/*.o > /lab/out/objects.sha256
echo 'disabled preprocessor parity, enabled objects and unchanged sm_120 reduction compiled'
