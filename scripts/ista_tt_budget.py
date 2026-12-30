"""T065: T055 saved counters and hypothetical TT lane budgets; no devices/weights."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1] / '.scratch/T055'


def summarize(arm):
    base = ROOT / arm
    log = (base / '.cache/basalt/8a03640ef3154ea5/engine.log').read_text()
    stats = []
    for run in ['first', 'second']:
        records = [json.loads(line) for line in (base / (run + '.jsonl')).read_text().splitlines()]
        stream, = [r for r in records if r['kind'] == 'stream']
        assert stream['ok'] and stream['finish_reason'] == 'length'
        stats.append(stream['server_timings'])
    def count(field):
        return sum(r[field] for r in stats)
    n, w = count('predicted_n'), count('decode_windows')
    assert n == count('decode_window_tokens') == 10240
    us = count('predicted_ms') * 1000
    layers = w * 40
    rows = w + count('draft_n')
    local = re.findall(r'\((\d+) hits / (\d+) lookups\)', log)
    assert len(local) == 2
    cpu = sum(int(total) - int(hits) for hits, total in local)
    all_routes = sum(int(total) for _, total in local) + sum(map(int, re.findall(r'; (\d+) more read by the GPU', log)))
    tier = int(re.search(r'TIER final: (\d+) lookups:', log)[1])
    pool_us = float(re.search(r"pool's batches: \d+ MB in ([\d.]+) ms", log)[1]) * 1000
    print(arm, 'n,windows,offered,accepted,verify_rows,lookup,lookup_minus_final,cpu',
          n, w, count('draft_n'), count('draft_n_accepted'), rows, all_routes, all_routes-tier, cpu)
    print(f'{n*1e6/us=:.4f} tok/s {us/n=:.3f} us/token {n/w=:.4f} {rows/w=:.4f} {us/layers=:.3f} us/layer-window')
    print(f'{all_routes/layers=:.4f} {rows*240/all_routes=:.4f} {cpu/layers=:.4f} {pool_us/cpu=:.3f} {pool_us/layers=:.3f}')
    return us, layers, cpu, pool_us


def main():
    solo, layers, cpu, pool = summarize('solo1')
    target, *_ = summarize('peer1')
    need = (solo - target) / layers
    unit = pool / cpu
    print(f'gap {(solo-target)/10240:.3f} us/token {need=:.3f} us/layer-window on solo schedule; {target/layers=:.3f}')
    print(f'linear pool proxy: {need/unit:.3f} jobs/layer-window to save; {pool/layers-need:.3f} us left')
    for label, service in [('resident', 517.872), ('compact r1', 517.872 + 32.730),
                           ('compact r4', 516.233 + 50.511), ('padded r1', 517.872 + 238.465)]:
        print(f'{label}: {service:.3f} us, all-CPU serial {(service*cpu/1e6):.2f}s, '
              f'jobs for 1 TT + saving {((service+need)/unit):.2f}, '
              f'jobs/visit ceiling at target if other work free {target/layers/service:.2f}')
    for d in range(4, 10):
        print(f'{d} CPU jobs: proxy baseline {unit*d:.1f} us, TT ceiling for avg saving {unit*d-need:.1f} us')


if __name__ == '__main__':
    main()
