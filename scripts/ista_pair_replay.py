"""T132: held-out T122 opportunity and timing thresholds. Aggregate stdout only."""
from collections import Counter
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ista_exclusive as ex
from ista_exclusive import require


@lru_cache(maxsize=1024)
def masks(t, count, low, high):
    return tuple((m, (m & -m).bit_length()-1) for m in range(1,1<<t)
                 if m.bit_count()==count and low <= (m & -m).bit_length()-1 <= high)


def candidates(counts,t):
    # At prefix boundary s, no more than 6*s groups can have appeared.
    # At least enough groups to fill 6*s slots and place all heavy hitters.
    low = [i//6 for i in range(len(counts))]
    high = [t-1]*len(counts)
    for s in range(1,t):
        slots = 6*s
        needed = 0
        for i,c in enumerate(counts):
            if slots>0 or c>t-s:
                needed = i+1
            slots -= min(c,s)
        for i in range(needed):
            high[i] = min(high[i],s-1)
    choices = [masks(t,c,a,b) for c,a,b in zip(counts,low,high)]
    require(all(choices),'inconsistent row domains')
    return choices


@lru_cache(maxsize=4096)
def bounds(A,B):
    # Relax the other groups' simultaneous capacity constraints.
    common = [(a&b).bit_count() for a,i in A for b,j in B if i<=j]
    require(bool(common),'inconsistent pair')
    return min(common),max(common)


def test():
    rng = random.Random(132)
    for t in range(1,9):
        for _ in range(80):
            rows = {}
            for i in range(t):
                for e in rng.sample(range(rng.randint(6,48)),6):
                    rows[e] = rows.get(e,0) | 1<<i
            truth = list(rows.values())
            sets = candidates([a.bit_count() for a in truth],t)
            for i,j in combinations(range(len(sets)),2):
                lo,hi = bounds(sets[i],sets[j])
                require(lo<=(truth[i]&truth[j]).bit_count()<=hi,'unsafe bound')


def replay(visits,rank,k,charges,expected):
    stats = Counter()
    serial = Counter()
    jobs = []
    for layer,groups,d,f,_ in visits:
        counts = [n for _,n,_ in groups]
        t,r = divmod(sum(counts),6)
        require(not r and 1<=t<=8,'invalid width')
        selected = [i for i,(e,_,_) in enumerate(groups) if rank[layer][e]<k]
        n = len(selected)
        if not n:
            continue
        p = n//2
        serial.update(visits=1,groups=n)
        costs = [charges[str(1<<(counts[i]-1).bit_length())] for i in selected]
        for q,seq in zip(('p50','p95'),zip(*costs)):
            cost = sum(seq)
            serial[q+'_service_ns'] += cost
            for name,room in [('drain',d),('file',f)]:
                serial[q+'_'+name+'_fit'] += cost<=room
                serial[q+'_'+name+'_over_ns'] += max(0,cost-room)
        serial_ns = sum(c[0] for c in costs)
        for ns in (0,700000):
            stats[f'exact_two_only_{ns}_over_ns'] += max(0,(ns if n==2 else serial_ns)-f)
        singleton = costs[-1][0] if n%2 else 0
        jobs.append((p,singleton,d,f))
        stats.update(exact_two=n==2, multi=n>2, pair_visits=p>0, pairs=p,
                     choices=n*(n-1)//2, singletons=n%2, single_only=n==1)
        if not p:
            continue
        sets = candidates(counts,t)
        for i,j in zip(selected[::2],selected[1::2]):
            a,b = counts[i],counts[j]
            lo,hi = bounds(sets[i],sets[j])
            stats.update(shared_min=lo,shared_max=hi,disjoint=hi==0,shared=lo>0,
                         uncertain=lo==0<hi,identical_min=lo==a==b,identical_max=hi==a==b,
                         partial_min=lo>0 and not hi==a==b,partial_max=hi>0 and not lo==a==b,
                         assignments=a+b,unique_masks=len(sets[i])==len(sets[j])==1,
                         known_first_row_slots=j<6, count_only_min=max(0,a+b-t),count_only_max=min(a,b))
    require(all(serial[key]==expected[key] for key in expected if key!='span_gib'),'serial mismatch')
    n,p,s = serial['groups'],stats['pairs'],stats['singletons']
    require(n==2*p+s and p==stats['disjoint']+stats['shared']+stats['uncertain'],'accounting')
    stats.update(serial_waves=5*n, pair_waves=9*p+5*s, serial_stage_bytes=163840*n,
                 pair_stage_bytes=245760*p+163840*s, extra_dram_bytes=327680*p,
                 pair_args_bytes=7040*p, serial_paired_ns=serial['p50_service_ns']-sum(x[1] for x in jobs))

    def screen(pair_ns):
        sample = Counter()
        for p,s,d,f in jobs:
            service = p*pair_ns+s
            sample.update(service_ns=service, drain_fit=service<=d,file_fit=service<=f,
                          file_over_ns=max(0,service-f))
        return sample

    # Largest integer all-in ns per pair for 25% less aggregate positive F overrun.
    def passes(ns):
        return 4*screen(ns)['file_over_ns']<=3*serial['p50_file_over_ns']
    low,high = 0,2000000
    require(passes(low) and not passes(high),'no crossing')
    while low+1<high:
        mid = (low+high)//2
        if passes(mid): low=mid
        else: high=mid
    return dict(serial=serial,structure=stats,target_ns=low,
                paired={ns:screen(ns) for ns in (0,600000,700000,800000,low)})


def main():
    test()
    budget = json.loads((ex.ROOT/'.scratch/T105/budget.json').read_text())
    layout,scopes = ex.metadata()
    scope = scopes['anchors']
    results = {}
    for label,host in ex.HOST.items():
        visits,rank = ex.observations(label,scope)
        results[label] = {}
        for k in (180,227):
            size = ex.storage(layout,scope,host,k)['card_bytes']['888']
            result = replay(visits,rank,k,budget['charges_ns'],budget[label][str(k)])
            result.update(card_bytes=size,scope_visits=len(visits))
            results[label][k] = result
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    main()
