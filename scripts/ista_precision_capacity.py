"""Offline T101: per-card resident mirror budgets and held-out complete admissions."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'probes/ista_shadow'))
import analyze as shadow
from analyze import require, v2

BUDGET = 34178731008 - (256 + 1024 + 600) * 2**20
TILES = (5120//32) * (2304//32)
# Bytes per 32x32 tile, including one shared exponent byte per 16 BFP values.
PAGE = {b: 1024*b//8 + (0 if b == 16 else 64) for b in (16, 8, 4, 2)}
FORMATS = {'BF16': (16,)*3, '888': (8,)*3, '844': (8,4,4), '444': (4,)*3, '222': (2,)*3}
EXPERT = {k: TILES*sum(PAGE[b] for b in fmt) for k,fmt in FORMATS.items()}


def metadata():
    raw = (ROOT/'.scratch/T049/experts.layout').read_bytes()
    require(sha256(raw).hexdigest() == '3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b', 'layout mismatch')
    layout = [tuple(map(int, line.split())) for line in raw.splitlines()[1:]]
    iq = {i for i,g,d,_,n in layout if g == d == 19 and n == 6912000}
    anchors = {0,4,14,21,31,36}
    require(anchors < iq and len(iq) == 16, 'unexpected IQ mix')
    return layout, {'all': set(range(40)), 'iq': iq, 'anchors': anchors}


def read(run, layout):
    base = ROOT/'.scratch'/run/'on'
    paths = [base/f'{p}.jsonl' for p in ('first','second')]
    extra = None
    if run == 'T099':
        data, extra = shadow.load(base/'trace/ista-shadow.bin')
        checked = shadow.summarize(data, extra, paths)
        require(checked['timings_matched'], 'shadow reconciliation')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        summary = v2.summarize(data)
        v2.reconcile(summary, paths)
        require(summary['server_counters_matched'], 'v2 reconciliation')
    train = [Counter() for _ in range(40)]
    test = []
    phase = 0
    stats = Counter()
    for i,r in enumerate(v2.records(data)):
        layer = r['layer']
        groups = r['groups']
        require(all(t in ('main','ram','refill_pending','refill_ready') for _,_,t in groups), 'unsupported tier or mapped fallback')
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra, i*shadow.EXTRA.size)
            require(fields[11] == layout[layer][-1], 'shadow layer bytes')
            need = {e for j,(e,_,_) in enumerate(groups) if fields[0] >> j & 1}
        else:
            need = {e for e,_,t in groups if t.startswith('refill')}
        if not phase:
            stats['train_visits'] += 1
            train[layer].update(need)
        else:
            stats['test_visits'] += 1
            if need:
                wait = r['ns']['wait_ns']
                stats.update(refill_visits=1, refill_groups=len(need), wait_ns=wait)
                test.append((layer, need, wait))
        phase += int(r['terminal'])
    require(phase == 2, 'request split')
    return train, test, stats


def rank(train):
    # First shuffle within layer exactly as T075; random interleaving breaks
    # equal-count ties across layers without changing order within each layer.
    rng = random.Random(75)
    interleave = random.Random(101)
    rows = []
    for layer, counts in enumerate(train):
        ids = list(range(384))
        rng.shuffle(ids)
        ties = sorted(interleave.random() for _ in ids)
        rows.extend((-counts[e], tie, layer, e) for tie,e in zip(ties, ids))
    return [(layer,e) for _,_,layer,e in sorted(rows)]


def place(order, scope, size, mode):
    slots = BUDGET//size
    counts = [sum(l//20 == card for l in scope) for card in range(2)]
    uniform = [min(384,slots//n) for n in counts]
    used = [0,0]
    mirror = [set() for _ in range(40)]
    for layer,e in order:
        card = layer//20
        if layer not in scope or used[card] >= slots:
            continue
        if mode == 'uniform' and len(mirror[layer]) >= uniform[card]:
            continue
        mirror[layer].add(e)
        used[card] += 1
    for c,n in enumerate(counts):
        require(used[c] == (uniform[c]*n if mode == 'uniform' else min(slots,384*n)), 'placement capacity')
    return mirror, [u*size for u in used], uniform


def score(mirror, test):
    out = {}
    for cap in (1,2):
        stat = Counter(visits=0, groups=0, wait_ns=0, zero_wait=0)
        for layer, need, wait in test:
            if 0 < len(need) <= cap and need <= mirror[layer]:
                stat.update(visits=1, groups=len(need), wait_ns=wait, zero_wait=not wait)
        out[cap] = stat
    require(out[2]['groups'] == 2*out[2]['visits']-out[1]['visits'], 'paired admissions')
    return out


def main():
    layout, scopes = metadata()
    output = dict(budget_per_card=BUDGET, bytes_per_expert=EXPERT)
    for run in ('T099','T073'):
        train, test, stats = read(run, layout)
        order = rank(train)
        result = output[run] = dict(timings_matched=True, stats=stats)
        for name,scope in scopes.items():
            ideal = [set(range(384)) if l in scope else set() for l in range(40)]
            block = result[name] = dict(ceiling=score(ideal, test))
            for fmt,size in EXPERT.items():
                entry = block[fmt] = {}
                for mode in ('uniform','skew'):
                    mirror, used, uniform = place(order, scope, size, mode)
                    if mode == 'uniform' and fmt == '222' and name == 'all':
                        require(mirror == shadow.rank(train), 'T075 rank mismatch')
                    entry[mode] = dict(admitted=score(mirror, test), used_bytes=used)
                    entry['uniform_per_layer'] = uniform
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
