#!/usr/bin/env bash
# From root: nice -n 10 taskset -c 6 bash probes/ista_budget_control/run.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
ulimit -c 0
out="$PWD/.scratch/T181"
mkdir -p "$out"
export TMPDIR="$out"
python3 -IBS - <<'PY'
from pathlib import Path
probe = Path('probes/ista_plan_caps')
out = Path('.scratch/T181')
extract = (probe/'extract.py').read_text()
assert extract.count('.scratch/T141') == 2
exec(compile(extract.replace('.scratch/T141',str(out)), 'T141.extract', 'exec'), {})
# Only use the stock allocation function. Omit T135's differential variants.
fixture = (out/'allocator.inc').read_text()
assert fixture.count('#include "filtered.inc"') == 1
(out/'allocator.inc').write_text(fixture.split('#include "filtered.inc"')[0]+'}\n')
plan = (probe/'plan.cpp').read_text()
assert plan.count('void budget_checks(')==1
(out/'sizing.inc').write_text(plan.split('void budget_checks(')[0]+'}\n')
PY
g++ -std=c++17 -O1 -Wall -Wextra -Werror -D_GLIBCXX_ASSERTIONS -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$out/include" -I"$out" -Iprobes/ista_caps probes/ista_budget_control/control.cpp -o "$out/control"
(cd "$out" && ./control) | tee "$out/results.txt"
