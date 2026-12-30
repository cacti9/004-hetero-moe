"""T129: aggregate-only, shared-link mirror replay on frozen held-out histories."""
from collections import Counter
from heapq import heappop, heappush
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_precision_capacity import (BUDGET, EXPERT, ROOT, metadata, place, rank,
                                     require, score, shadow, v2)


def history(run, layout):
    # T101 split, retaining the lookup and release clock for delayed visibility.
    base = ROOT/'.scratch'/run/'on'
    paths = [base/f'{p}.jsonl' for p in ('first', 'second')]
    extra = None
    if run == 'T099':
        data, extra = shadow.load(base/'trace/ista-shadow.bin')
        checked = shadow.summarize(data, extra, paths)
        require(checked['timings_matched'], 'shadow reconciliation')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        checked = v2.summarize(data)
        v2.reconcile(checked, paths)
        require(checked['server_counters_matched'], 'v2 reconciliation')
    train = [Counter() for _ in range(40)]
    test = []
    phase = 0
    for i, r in enumerate(v2.records(data)):
        l, groups = r['layer'], r['groups']
        require(all(t in ('main','ram','refill_pending','refill_ready') for _,_,t in groups), 'unsupported tier')
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra, i*shadow.EXTRA.size)
            require(fields[11] == layout[l][-1], 'layer bytes')
            need = {e for j,(e,_,_) in enumerate(groups) if fields[0] >> j & 1}
        else:
            need = {e for e,_,t in groups if t.startswith('refill')}
        if not phase:
            train[l].update(need)
        else:
            ns = r['ns']
            test.append((l, need, ns['lookup_begin'], ns['released'], ns['wait_ns']))
        phase += int(r['terminal'])
    require(phase == 2, 'request split')
    return train, test


def replay(train, order, seed, events, size, rate, cold, adaptive, limit=None):
    # rate in decimal GB/s = bytes/ns. One transfer, no queue for replacements.
    duration = (size+rate-1)//rate
    count = [c.copy() for c in train]
    resident = [set() if cold else s.copy() for s in seed]
    heaps = [[], []]
    ties = {key:i for i,key in enumerate(order)}
    def refresh(l, e):
        heappush(heaps[l//20], (count[l][e], -ties[l,e], l, e))

    initial = [(l,e) for l,e in order if e in seed[l]]
    if not cold:
        for key in initial:
            refresh(*key)
    origin = events[0][2]
    preload = len(initial)*duration
    cursor = 0 if cold else len(initial)
    pending = None
    valid = {}  # replacements currently resident -> used in an admission?
    seen = set()
    hits = []
    stats = Counter(moves=0, reloads=0, used=0, busy_drops=0, inflight_requests=0)

    def advance(now):
        nonlocal cursor, pending
        while cursor < len(initial) and origin+(cursor+1)*duration <= now:
            l,e = initial[cursor]
            resident[l].add(e)
            refresh(l,e)
            cursor += 1
        if pending and pending[0] <= now:
            _,l,e = pending
            resident[l].add(e)
            valid[l,e] = False
            refresh(l,e)
            pending = None

    for l,need,lookup,release,_ in events:
        advance(lookup)
        hit = 0 < len(need) <= 2 and need <= resident[l]
        hits.append(hit)
        if hit:
            for e in need:
                if valid.get((l,e)) is False:
                    valid[l,e] = True
                    stats['used'] += 1
        if pending and pending[1] == l and pending[2] in need:
            stats['inflight_requests'] += 1
        if not adaptive or not need:
            continue
        advance(release)
        count[l].update(need)
        for e in need & resident[l]:
            refresh(l,e)
        absent = need - resident[l]
        if not absent or (limit is not None and stats['moves'] >= limit):
            continue
        if pending or cursor < len(initial):
            stats['busy_drops'] += 1
            continue
        candidate = max(absent, key=lambda e: (count[l][e], -ties[l,e]))
        h = heaps[l//20]
        while h:
            freq,_,a,b = h[0]
            if b in resident[a] and freq == count[a][b]:
                break
            heappop(h)
        require(h and a//20 == l//20, 'missing victim')
        if count[l][candidate] <= freq:
            continue
        heappop(h)
        resident[a].remove(b)  # invalidate before any bytes arrive
        valid.pop((a,b), None)
        pending = release+duration,l,candidate
        stats['moves'] += 1
        stats['reloads'] += int((l,candidate) in seen or candidate in seed[l])
        seen.add((l,candidate))
    end = events[-1][3]
    advance(end)
    require(sum(map(len,resident))+int(bool(pending)) == cursor, 'slot conservation')
    stats.update(initial_bytes=len(initial)*size, initial_ns=preload, move_bytes=stats['moves']*size,
                 move_ns=stats['moves']*duration, seed_ready=cursor,
                 tail_ns=max(0, origin+preload-end if cold else 0, pending[0]-end if pending else 0))
    return hits, stats


def summarize(events, hits, base):
    out = Counter(visits=0, groups=0, wait_ns=0, zero_wait=0, gained=0, lost=0, gain_ns=0, loss_ns=0)
    for (_,need,_,_,wait), hit, ref in zip(events, hits, base):
        if hit:
            out.update(visits=1, groups=len(need), wait_ns=wait, zero_wait=not wait)
        if hit != ref:
            if hit:
                out.update(gained=1, gain_ns=wait)
            else:
                out.update(lost=1, loss_ns=wait)
    return out


def checks():
    # Synthetic: equal counts cannot replace. Then evict, hold slot invalid
    # across both demands, and publish exactly on completion, never retroactively.
    train = [Counter({0:1})]
    args = train, [(0,0),(0,1)], [{0}]
    prefix = [(0,{1},0,1,0),(0,{1},2,3,0),(0,{0},4,5,0),(0,{1},6,7,0)]
    def play(ev):
        return replay(*args, ev, 5, 1, False, True)
    hits,stats = play(prefix+[(0,{1},8,9,0)])
    require(hits == [False]*4+[True] and stats['moves']==1 and stats['used']==1, 'visibility')
    require(play(prefix)[0] == hits[:4] == play(prefix+[(0,{0},8,9,1)])[0][:4], 'prefix')
    require(play([(l,n,b,r,1) for l,n,b,r,_ in prefix]) == play(prefix), 'wait leakage')
    require(train == [Counter({0:1})] and args[2] == [{0}], 'seed mutation')


def main():
    checks()
    layout, scopes = metadata()
    result = dict(bytes_per_card=BUDGET)
    for run in ('T099','T073'):
        train,events = history(run, layout)
        test = [(l,n,w) for l,n,_,_,w in events if n]
        block = result[run] = dict(visits=len(events), refill_visits=len(test),
            groups=sum(len(n) for _,n,_ in test), wait_ns=sum(w for _,_,w in test),
            span_ns=events[-1][3]-events[0][2], reconciled=True)
        order = rank(train)
        for fmt,size in EXPERT.items():
            seed,used,_ = place(order, scopes['all'], size, 'skew')
            ref = score(seed,test)[2]
            cases = block[fmt] = dict(size=size, used=used)
            for rate,cold in ((3,False),(1,False),(8,False),(3,True)):
                args = train,order,seed,events,size,rate,cold
                base,s = replay(*args, False)
                require(replay(*args, True, limit=0) == (base,s), 'zero-move equivalence')
                static = summarize(events,base,base)
                if not cold:
                    require(all(static[k]==v for k,v in ref.items()), 'T101 mismatch')
                hits,a = replay(*args, True)
                if rate==3 and not cold:
                    part = events[:len(events)//2]
                    truncated,_ = replay(train,order,seed,part,size,rate,cold,True)
                    require(hits[:len(part)] == truncated, 'prefix drift')
                cases[f'{rate}_{"cold" if cold else "warm"}'] = dict(static=static|dict(s),
                    adaptive=summarize(events,hits,base)|dict(a))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
