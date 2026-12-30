#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
mkdir -p .scratch/T303
printf '%s  %s\n' 4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4 .scratch/T041/data/profiles/deepseek41-40x384.prof 68d713b58bbc98af4a709c1415c9323b0faa15e754bda91575e60e2a5621851a probes/ista_variable_caps/caps.hpp bf9adb22a18f98333b2720bc5d6c7a52759ccc4bd44a30f19e41953665c74898 .scratch/T298/aggregate.json | sha256sum -c
printf '%s  %s\n' 9e4aa107c160537c1e74f78f998c39d91a77377c64a2b43a53f7e505a41fff8c .scratch/T003/basalt/include/basalt/core/tier_policy.hpp dc3376ee97c63fe73ba111d1484049556ac3a2121199c0857fbea56877372f9e .scratch/T003/basalt/include/basalt/core/expert_cache.hpp d44c98d26c37522b837a7bbe14e7580c1238047e63f9106197b4cdcc7f6a39e7 .scratch/T003/basalt/src/core/expert_cache.cpp | sha256sum -c
python3 - <<'PY'
import json,re
s=open('probes/ista_variable_seed/test.cpp').read(); c=list(map(int,re.search(r'Caps varied=\{([^}]*)\}',s).group(1).split(',')))
assert c==json.load(open('.scratch/T298/aggregate.json'))['plan']['caps']
PY
c++ -std=c++17 -O1 -g -fsanitize=undefined -D_GLIBCXX_ASSERTIONS probes/ista_variable_seed/test.cpp -o .scratch/T303/test
.scratch/T303/test .scratch/T041/data/profiles/deepseek41-40x384.prof
