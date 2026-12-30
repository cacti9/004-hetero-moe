"""Compare native rows to historical placement aggregates, not events."""
import json
from pathlib import Path

root = Path('.scratch')
prior = json.loads((root/'T103/aggregate.json').read_text())
model = json.loads((root/'T110/budget.json').read_text())
results = {}
checks = 0
for line in (root/'T141/results.txt').read_text().splitlines():
    if line.startswith('base '):
        continue
    name, *numbers = line.split()
    cover, a, b, raw, padded, delta, tracking, growth = map(int, numbers)
    scope, fmt, k = name.split('-')
    results.setdefault(name,{})[cover] = delta / 2**30
    assert max(a,b) <= 32207408128 and padded >= raw and tracking == padded//36
    if scope == 'iq':
        store = 'ternary_plus_side' if fmt.startswith('C') else 'scale_and_offset_fp32'
        unit = model['storage'][store]['bytes'] * int(k)
        split = (8,8) if fmt.endswith('8') else (9,7)
        assert (a,b) == tuple(unit*c for c in split)
    if cover not in (222,223):
        continue
    run = 'T099' if cover == 222 else 'T073'
    if scope == 'iq' and fmt.startswith('C'):
        old = model[run][k]
        assert old['span_gib'] == delta/2**30 and old['needs_rebalance'] == fmt.endswith('8')
    elif scope != 'iq' and k in prior[run][scope]:
        old = prior[run][scope][k]['storage']
        assert old['card_bytes'][fmt] == a == b and old['delta_padded'] == delta
        assert old['regrowth_slots_per_other_layer'] == growth
    else:
        continue
    checks += 1
assert checks == 18 and len(results) == 12
for name, scenarios in results.items():
    assert len(scenarios) == 4
    print(name, *(f'{scenarios[c]:.3f}' for c in sorted(scenarios)))
print(f'{checks} T103/T110 differential cases passed')
