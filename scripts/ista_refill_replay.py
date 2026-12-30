"""T075: offline train/test replay. Stdout is aggregate only; no record dumps."""
import json
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'probes/ista_trace_v2'))
import decode

BASE = ROOT / '.scratch/T073/on'
SIZES = (130, 145, 208)
# T039 single-row p50 (flat padded work), T040 paired RT p50; ns.
PAD = 517872 + 238465
COMPACT = [0, 32730, 36530, 43520.5, 50511, 56601, 62691, 69851.5, 77012]


def train(events):
    freq = [Counter() for _ in range(40)]
    refill = [Counter() for _ in range(40)]
    for r in events:
        layer = r['layer']
        for e, _, tier in r['groups']:
            freq[layer][e] += 1
            if tier.startswith('refill'):
                refill[layer][e] += 1
        if r['terminal']:
            return freq, refill
    raise ValueError('missing train boundary')


def rank(seed, policy, freq, refill):
    rng = random.Random(seed)
    order = []
    for f, m in zip(freq, refill):
        ids = list(range(384))
        rng.shuffle(ids)
        if policy == 'refill':
            ids.sort(key=m.__getitem__, reverse=True)
        elif policy != 'random':
            ids.sort(key=f.__getitem__, reverse=(policy == 'hot'))
        order.append(ids)
    return order


def test_data(events):
    stats = Counter()
    visits = []
    misses = []
    uniques = [set() for _ in range(40)]
    for r in events:
        t = r['ns']
        layer = r['layer']
        groups = r['groups']
        ids = [e for e, _, _ in groups]
        need = [e for e, _, tier in groups if tier.startswith('refill')]
        pending = [e for e, _, tier in groups if tier == 'refill_pending']
        stats.update(tier for _, _, tier in groups)
        stats['groups'] += len(groups)
        stats['refill_groups'] += len(need)
        stats['wait_visits'] += int(t['wait_ns'] > 0)
        stats['wait_ns'] += t['wait_ns']
        stats['single_refill_visits'] += int(len(need) == 1)
        slack = t['drained'] - t['lookup_end']
        visits.append((layer, ids, slack))
        if need:
            misses.append((layer, need, pending, slack, t['wait_ns'], r['rows']))
            uniques[layer].update(need)
    stats['refill_visits'] = len(misses)
    stats['visits'] = len(visits)
    stats['distinct_refill_pairs'] = sum(map(len, uniques))
    stats['layers_over_145_distinct_refills'] = sum(len(u) > 145 for u in uniques)
    return stats, visits, misses


def mirrored(resident, misses):
    c = Counter()
    for layer, need, pending, slack, wait, rows in misses:
        selected = resident[layer]
        n = sum(e in selected for e in need)
        if not n:
            continue
        full = n == len(need)
        c['groups'] += n
        c['any'] += 1
        c['all'] += full
        c['any_wait_visits'] += wait > 0
        c['all_wait_visits'] += full and wait > 0
        c['any_wait_ns'] += wait
        c['all_pending_wait_ns'] += wait if all(e in selected for e in pending) else 0
        c['all_wait_ns'] += wait if full else 0
        # Pay even for partial coverage or zero wait. No budget credit there.
        for label, cost in [('pad', PAD*n), ('compact', 517872*n + COMPACT[rows])]:
            c[label+'_ns'] += cost
            c[label+'_half_ns'] += max(0, cost - slack/2)
            c[label+'_full_ns'] += max(0, cost - slack)
            c[label+'_fits_serial'] += full and wait >= cost
            c[label+'_fits_overlap'] += full and wait > 0 and slack + wait >= cost
    return c


def exclusive(resident, visits):
    c = Counter()
    for layer, ids, slack in visits:
        n = sum(e in resident[layer] for e in ids)
        c['visits'] += n > 0
        c['groups'] += n
        c['pad_ns'] += PAD*n
        c['pad_full_ns'] += max(0, PAD*n - slack)
    return c


def main():
    data = decode.load(BASE / 'trace/ista-v2.bin')
    summary = decode.summarize(data)
    decode.reconcile(summary, [BASE / f'{p}.jsonl' for p in ('first', 'second')])
    events = decode.records(data)
    freq, refill = train(events)
    stats, visits, misses = test_data(events)
    decode.require(len(visits) == 40*summary['requests'][1]['windows'], 'test split')
    decode.require(not stats['mapped'] and stats['main'] + stats['ram'] + stats['refill_groups'] == stats['groups'], 'unexpected tier')
    result = {'requests': summary['requests'], 'test': stats, 'train_refill_groups': sum(sum(c.values()) for c in refill),
              'train_distinct_refill_pairs': sum(map(len, refill)), 'mirror': {}, 'static_cold': {}}
    for policy in ('refill', 'hot', 'cold', 'random'):
        samples = {size: [] for size in SIZES}
        for seed in range(75, 75 + (32 if policy == 'random' else 1)):
            order = rank(seed, policy, freq, refill)
            for size in SIZES:
                resident = [set(ids[:size]) for ids in order]
                m = mirrored(resident, misses)
                decode.require(m['all'] <= m['any'] <= len(misses) and m['groups'] <= stats['refill_groups'] and
                               m['all_wait_ns'] <= m['all_pending_wait_ns'] <= m['any_wait_ns'] <= stats['wait_ns'], 'coverage')
                samples[size].append(m)
                if policy == 'cold':
                    result['static_cold'][size] = exclusive(resident, visits)
        result['mirror'][policy] = {size: {k: mean(s[k] for s in seq) for k in seq[0]} for size, seq in samples.items()}
        if policy == 'random':
            ranges = result['random_all_wait_ns_range'] = {}
            for size, seq in samples.items():
                vals = [s['all_wait_ns'] for s in seq]
                ranges[size] = [min(vals), max(vals)]
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
