"""T103 offline A02/A03: static homes, exact layout and aggregate timing screens."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_precision_capacity import BUDGET, EXPERT, ROOT, metadata, require, shadow, v2

MAIN = 31
HOST = {'T099': 222, 'T073': 223}
MAX_TT = 384 - MAIN
HUGE = 2**21


def padded(size):
    return (size + HUGE - 1)//HUGE*HUGE


def observations(run, layers):
    base = ROOT/'.scratch'/run/'on'
    paths = [base/f'{p}.jsonl' for p in ('first','second')]
    if run == 'T099':
        data, extra = shadow.load(base/'trace/ista-shadow.bin')
        require(shadow.summarize(data, extra, paths)['timings_matched'], 'shadow counters')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        summary = v2.summarize(data)
        v2.reconcile(summary, paths)
        require(summary['server_counters_matched'], 'v2 counters')
    phase = 0
    train = [Counter() for _ in range(40)]
    visits = []
    for r in v2.records(data):
        layer = r['layer']
        groups = r['groups']
        if not phase:
            train[layer].update(e for e,_,_ in groups)
        elif layer in layers:
            t = r['ns']
            visits.append((layer, groups, t['drained']-t['lookup_end'], t['file_done']-t['lookup_end'], t['wait_ns']))
        phase += int(r['terminal'])
    require(phase == 2, 'request split')
    rng = random.Random(75)
    ranks = []
    for counts in train:
        ids = list(range(384))
        rng.shuffle(ids)
        ids.sort(key=counts.__getitem__)
        ranks.append({e:i for i,e in enumerate(ids)})
    return visits, ranks


def storage(layout, scope, host, k):
    blobs = [row[-1] for row in layout]
    after = MAX_TT-k
    # Retain one swap spare even when the affected layer has no RAM homes.
    def span(l, n):
        return padded(blobs[l]*(n+1))
    old = sum(span(l,host) for l in scope)
    new = sum(span(l,after) for l in scope)
    rest = set(range(40))-scope
    # Illustrative new allocator using slack for equal additional slots elsewhere.
    baseline = sum(span(l,host) for l in rest)
    increments = [sum(span(l,n) for l in rest)-baseline for n in range(host,MAX_TT+1)]
    extra = max(i for i,b in enumerate(increments) if b <= max(0,old-new))
    return dict(ram_per_layer=after, payload_delta=sum(blobs[l]*(host-after) for l in scope),
                old_padded=old, new_padded=new, delta_padded=old-new,
                regrowth_slots_per_other_layer=extra, left_after_regrowth=old-new-increments[extra],
                card_bytes={fmt:size*k*(len(scope)//2) for fmt,size in EXPERT.items()
                            if fmt != '222' and size*k*(len(scope)//2) <= BUDGET})


def quantiles(values):
    seq = sorted(values)
    return {f'p{q}': seq[(len(seq)*q+99)//100-1] for q in (5,10,50,95,99,100)}


def replay(visits, ranks, scope, k):
    totals = Counter()
    hist = []
    per = {'drain':[], 'file_done':[], 'wait':[]}
    for l, groups, drain, done, wait in visits:
        if l not in scope:
            continue
        totals['scope_visits'] += 1
        totals['scope_wait_ns'] += wait
        n = 0
        for e,rows,tier in groups:
            rank = ranks[l][e]
            if rank >= MAX_TT:
                totals['static_main'] += 1
            elif rank >= k:
                totals['static_ram'] += 1
            else:
                n += 1
                totals['assignments'] += rows
                totals['from_'+tier] += 1
        if not n:
            continue
        hist.append(n)
        totals['tt_groups'] += n
        totals['tt_visits'] += 1
        totals['tt_visits_over_2'] += n > 2
        totals['tt_zero_wait_visits'] += wait == 0
        for label,ns in (('drain',drain),('file_done',done),('wait',wait)):
            totals[label+'_ns'] += ns
            per[label].append(ns/n/1000)
    require(totals['tt_groups'] == sum(hist) and totals['static_ram'] >= 0, 'group accounting')
    return dict(totals=totals, groups_per_active=quantiles(hist),
                budget_us={label:dict(quantiles(seq), pooled=totals[label+'_ns']/sum(hist)/1000)
                           for label,seq in per.items()})


def main():
    layout, scopes = metadata()
    six = scopes['anchors']
    four = {l for c in range(2) for l in sorted(i for i in six if i//20 == c)[:2]}
    two = {min(i for i in six if i//20 == c) for c in range(2)}
    out = {}
    for run, host in HOST.items():
        visits, ranks = observations(run, six)
        result = out[run] = dict(timings_matched=True, baseline_ram=host, baseline_file=MAX_TT-host)
        for name, layers, sizes in [('six',six,[130,131,151,227,285,353]),
                                    ('four',four,[227,353]), ('two',two,[353])]:
            block = result[name] = {}
            for k in sizes:
                row = block[k] = replay(visits, ranks, layers, k)
                row['storage'] = storage(layout, layers, host, k)
                require(row['storage']['card_bytes'], 'no fit')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
