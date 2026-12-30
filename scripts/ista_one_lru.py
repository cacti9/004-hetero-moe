"""T291: synthetic visit-atomic LRU, aggregate-only; not a stock replay."""
import json
from collections import Counter, OrderedDict
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_keep_spill import read, visit_data, train_ranks, metadata, HOST, MAX_TT, require, plan
from ista_one_job import score


def initial(end):
    # Lowest-priority resident first, hottest last; all 31 primary ranks pinned.
    return OrderedDict((r, None) for r in range(end, MAX_TT))


def step(cache, work, bank, mode):
    ids = {r for r, _ in work if r < MAX_TT}
    hits = ids & cache.keys()
    misses = ids - hits
    eligible = misses & bank
    chosen = max(eligible) if eligible and mode != 'control' else None
    reads = misses if mode == 'through' else misses - ({chosen} if chosen is not None else set())
    # Snapshot classification; no visit member may be evicted during this visit.
    for r in sorted(hits):
        cache.move_to_end(r)
    insert = misses if mode == 'through' else reads
    admitted = blocked = 0
    for r in sorted(insert):
        victim = next((x for x in cache if x not in ids), None)
        if victim is None:
            blocked += 1
            continue
        del cache[victim]
        cache[r] = None
        admitted += 1
    require(len(cache) == len(set(cache)), 'unique cache')
    require(len(ids) == len(hits) + len(reads) + (int(chosen is not None) if mode != 'through' else 0), 'conservation')
    return misses, reads, chosen, admitted, blocked


def run(first, held, ranks, scope, host):
    end = MAX_TT-host+48
    bank = set(range(end-48, end))
    counts = {k: Counter() for k in ('original', 'control', 'bypass', 'through')}
    pairs = {k: Counter() for k in ('bypass_vs_control', 'through_vs_control', 'bypass_vs_through', 'bypass_vs_original', 'through_vs_original')}
    for l in sorted(scope):
        lower = initial(end)
        original = initial(MAX_TT-host)
        for groups, _ in first[l]:
            work = [(ranks[l][e], n) for e,n,_ in groups]
            step(lower, work, set(), 'control')
            step(original, work, set(), 'control')
        caches = {'original': original, 'control': lower.copy(), 'bypass': lower.copy(), 'through': lower.copy()}
        require(list(caches['control']) == list(caches['bypass']) == list(caches['through']), 'fork')
        diverged = {k: False for k in pairs}
        for groups, _ in held[l]:
            work = [(ranks[l][e], n) for e,n,_ in groups]
            require(len({r for r,_ in work}) == len(work), 'unique groups')
            results = {}
            for name, cache in caches.items():
                mode = 'control' if name in ('original','control') else name
                miss, reads, chosen, admitted, blocked = step(cache, work, bank, mode)
                results[name] = miss
                c = counts[name]
                c.update(visits=1, groups=len(work), primary=sum(r>=MAX_TT for r,_ in work),
                         hits=sum(r<MAX_TT for r,_ in work)-len(miss), misses=len(miss), reads=len(reads), read_visits=bool(reads),
                         card=int(chosen is not None), card_eligible=len(miss & bank) if mode != 'control' else 0,
                         insertions=admitted, blocked=blocked)
                require(len(cache)==host-(0 if name=='original' else 48), 'capacity')
            for pair,c in pairs.items():
                a,b = pair.split('_vs_')
                x,y = results[a], results[b]
                changed = x != y
                c.update(changed_visits=changed, only_a=len(x-y), only_b=len(y-x),
                         changed_after_prior_divergence=changed and diverged[pair],
                         visits_after_prior_divergence=diverged[pair])
                diverged[pair] |= changed
    for name,c in counts.items():
        require(c['misses']==c['reads']+(0 if name=='through' else c['card']), 'total miss conservation')
        require(c['groups']==c['primary']+c['hits']+c['misses'], 'total group conservation')
    return {'policies': counts, 'comparisons': pairs}


def main():
    layout,scopes=metadata(); scope=scopes['iq']; require(len(scope)==16,'scope')
    out={}
    reference=json.loads((Path(__file__).resolve().parents[1]/'.scratch/T285/aggregate.json').read_text())
    for name,host in HOST.items():
        first,full=read(name,layout)
        ranks=train_ranks(first)
        _,ledger=plan([r[-1] for r in layout],scope,host,48,'tail')
        held=visit_data(full,len(first)); end=MAX_TT-host+48
        static=score(held,ranks,{l:set(range(end-48,end)) for l in scope},scope,end)['counts']
        ref=reference[name]['policies']['tail']['counts']
        require(all(static[k]==ref[k] for k in ('visits','file','dispatch','remain','fallback')), 'T285 static reconciliation')
        out[name]={'ledger':ledger, 'static_T285':{k:static[k] for k in ('visits','file','dispatch','remain','fallback')}, **run(visit_data(first),held,ranks,scope,host)}
    print(json.dumps(out,indent=2))

if __name__=='__main__': main()
