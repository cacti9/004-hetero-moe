"""T127: fixed T073 verification mix; stdlib, aggregate data only."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / '.scratch'
# Staged ns p50/p95 per visit, reports/expert-staged-device.md.
B2 = {1: (271583, 279232), 2: (274003, 284653),
      4: (277153, 286153), 8: (288373, 302183)}


def load(path):
    return json.loads((ROOT / path).read_text())


def require(ok):
    if not ok:
        raise ValueError('unexpected geometry, timing or count')


def inventory(meta):
    g = meta['geometry']
    require([g[k] for k in ('block_count', 'embedding_length', 'expert_feed_forward_length',
                            'expert_shared_count')] == [40, 5120, 2304, 1])
    require(g['swiglu_clamp_shexp'] == [10] * 40)
    ts = {k: t for k, t in meta['tensors'].items() if 'shexp' in k}
    require(len(ts) == 120)
    for i in range(40):
        for op in ('gate', 'up', 'down'):
            t = ts[f'blk.{i}.ffn_{op}_shexp.weight']
            require((t['type'], t['type_id'], t['bytes']) == ('Q5_K', 13, 8110080))
            require(t['shape'] == ([2304, 5120] if op == 'down' else [5120, 2304]))
    return sum(t['bytes'] for t in ts.values())


def bucket(w):
    require(1 <= w <= 8)
    return 1 << (w - 1).bit_length()


def cost(hist, charges, slack=0, extra=0):
    # ns; clip before aggregating. No banking early visits.
    return sum(n * max(0, charges[bucket(w)] + extra - slack) for w, n in hist.items())


def tests():
    require([bucket(i) for i in range(1, 9)] == [1, 2, 4, 4, 8, 8, 8, 8])
    for w in (0, 9):
        try:
            bucket(w)
        except ValueError:
            continue
        raise AssertionError(w)
    h, c = {1: 2, 3: 1}, {1: 10, 4: 40}
    require(cost(h, c) == 60 and cost(h, c, 20) == 20)
    require(cost(h, c, 20, 10) == 30 and cost(h, c, 50) == 0)


def main():
    tests()
    size = inventory(load('T049/meta'))
    layout = (ROOT / 'T049/experts.layout').read_text().splitlines()[1:]
    slot = sum(int(line.split()[-1]) for line in layout)
    require(len(layout) == 40 and slot * 384 == 114874122240)
    print('uniform extra GPU homes/layer, raw displaced B', size // slot, (size // slot) * slot)
    s = load('T073/summary.json')
    t = load('T073/opportunity.json')['total']
    h = {int(w): 40 * n for w, n in s['widths'].items()}
    n = sum(h.values())
    rows = sum(w * count for w, count in h.items())
    require(n == t['visits'] == 40 * s['windows'] == 137520)
    require(rows == 40 * (s['windows'] + s['offered']) == 474440)
    require(t['tokens'] == 10240 and s['server_counters_matched'])
    b8 = {int(w): v for w, v in load('T105/budget.json')['charges_ns'].items()}
    require(b8[1] == [390623, 408673] and b8[8] == [407903, 418314])
    print('Q5_K B', size, 'visits', n, 'rows', rows, 'padded USB B', n * 163840)
    print('TT weights B', {b: 40 * 3 * 5120 * 2304 // 1024 * tile
                           for b, tile in [(2, 320), (8, 1088)]})
    print('historical host region mean us', t['host_s'] * 1e6 / n)
    for base in (t['decode_s'], 170.5817):  # T073 on; T055 solo
        print('base s', base, 'needed us/visit for 80 tok/s', (base - t['tokens']/80)*1e6/n)
    for name, table in [('T091', B2), ('T105', b8)]:
        for j, label in enumerate(('p50', 'p95')):
            c = {w: v[j] for w, v in table.items()}
            print(name, label, 'serialized s', cost(h, c)/1e9, 'mean us', cost(h, c)/n/1000,
                  'draft 3x5 us', 3*c[8]/1000)
            for extra in (0, 50):
                print('extra us', extra, 'required mean removable us at slack 0/250/300/400/450 us',
                      [round(cost(h, c, slack*1000, extra*1000)/n/1000, 3)
                       for slack in (0, 250, 300, 400, 450)])
            if not j:
                print('no hide/no removal tok/s on T073', t['tokens']/(t['decode_s']+cost(h, c)/1e9))


if __name__ == '__main__':
    main()
