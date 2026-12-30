#!/usr/bin/env bash
set -euo pipefail
[[ $PWD == /lab/work ]]
ulimit -c 0
ulimit -v 4194304
src=src/models/deepseek41
units=(session session_step session_batch session_state session_prompt session_decode ops_kernels_attn ops_kernels_routed)
flags=(-std=c++20 -Iinclude -Isrc -Isrc/program/tokenizer -isystem /opt/cuda/include -DNDEBUG)
units+=(expert_tier_lookup)
unit() { if [[ $1 == expert_tier_lookup ]]; then echo src/core/$1.cpp; else echo "$src/$1.cpp"; fi; }
preprocess() { g++ "${flags[@]}" -E -P "$(unit "$1")" | grep -v '^[[:space:]]*$' | sha256sum; }
for u in "${units[@]}"; do preprocess "$u" > "/lab/out/$u.pin"; done
git apply --check /probe/serial.patch
git apply /probe/serial.patch
cp /old/{t158,provider}.hpp /probe/{serial,binding}.hpp "$src/"
for u in "${units[@]}"; do
    echo "checking $u"
    preprocess "$u" | cmp - "/lab/out/$u.pin"
    g++ "${flags[@]}" -DBASALT_T166=4 -O1 -c "$(unit "$u")" -o "/lab/out/$u.o"
done
for mode in 1 2 3 5; do
    g++ "${flags[@]}" -DBASALT_T166=$mode -fsyntax-only "$src/session.cpp"
done
g++ "${flags[@]}" -DBASALT_T166=4 -E -P "$src/ops_kernels_routed.cpp" | awk '/^bool KernelOps::routed_shared_window\(/{on=1} on' > /lab/out/routed.i
if grep -E 'kernels::wait_word|JoinWord jw|jw.raise|HostSpin|await_ids\(|cpu_relax' /lab/out/routed.i; then exit 1; fi
[[ $(grep -c 't166::serial(' /lab/out/routed.i) == 2 ]]
nvcc -arch=sm_120 --threads 1 -std=c++20 -Iinclude -Isrc -c "$src/ops.cu" -o /lab/out/ops.cu.o
sha256sum /probe/{serial.patch,serial.hpp,binding.hpp} /old/{t158,provider}.hpp /lab/out/*.o > /lab/out/objects.sha256
echo 'disabled parity and no-wait audit passed; enabled objects and unchanged sm_120 reduction compiled'
