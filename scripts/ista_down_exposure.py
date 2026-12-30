"""T256: private aggregate-only trace study; no model, runtime or device access."""
import json
import os
import resource
import sys
from pathlib import Path
from collections import Counter

resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'BLIS_NUM_THREADS'):
    os.environ[name] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_layer_homes import metadata, require, visits


def collect(run, layout):
    total = Counter()
    widths = {str(i): Counter() for i in range(1, 9)}
    windows = {str(i): Counter() for i in range(1, 9)}
    for r in visits(run, layout):
        total['all_layer_visits'] += 1
        if layout[r['layer']][2] != 19:
            continue
        total['iq_down_visits'] += 1
        cpu = [(n, tier) for _, n, tier in r['groups'] if tier != 'main']
        total['iq_down_groups_all_owners'] += len(r['groups'])
        total['iq_down_assignments_all_owners'] += 6*r['rows']
        total['cpu_active_visits'] += bool(cpu)
        windows[str(r['rows'])]['visits'] += 1
        windows[str(r['rows'])]['cpu_active_visits'] += bool(cpu)
        if cpu:
            # Whole-visit intervals, not CPU down duration or achievable savings.
            t = r['ns']
            total['active_file_region_ns'] += t['file_done'] - t['lookup_end']
            total['active_drain_region_ns'] += t['drained'] - t['lookup_end']
        for n, tier in cpu:
            require(1 <= n <= 8 and n <= r['rows'], 'width')
            tier = 'refill' if tier.startswith('refill') else tier
            require(tier in ('ram', 'refill'), 'unsupported CPU tier')
            total['cpu_groups'] += 1
            total['cpu_assignments'] += n
            widths[str(n)]['groups'] += 1
            widths[str(n)]['assignments'] += n
            widths[str(n)][tier + '_groups'] += 1
            windows[str(r['rows'])]['cpu_groups'] += 1
    require(sum(w['groups'] for w in widths.values()) == total['cpu_groups'], 'group partition')
    require(sum(w['assignments'] for w in widths.values()) == total['cpu_assignments'], 'row partition')
    require(sum(w['visits'] for w in windows.values()) == total['iq_down_visits'], 'visit partition')
    return dict(totals=total, cpu_group_width=widths, verification_window_width=windows)


def main():
    layout, scopes = metadata()
    down = {l for l, _, d, _, _ in layout if d == 19}
    require(down == scopes['iq'] and len(down) == 16, 'down layout')
    result = {'scope': 'second request verification only; aggregate counts',
              'iq1s_down_layers': len(down),
              'T099': collect('T099', layout), 'T073': collect('T073', layout)}
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
