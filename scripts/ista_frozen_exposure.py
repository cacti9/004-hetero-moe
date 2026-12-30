"""T151: transfer one hot prefix; price synthetic displacement. Aggregates only."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_quality_exposure import (SOURCE, duration, events, metadata, rank, read,
                                   require, sweep)

SIZES = (8,16,32,64)


def counts(records):
    c = Counter()
    for r in records:
        for e,n,_ in r['groups']:
            c[r['layer'],e] += n
    return c


def freeze(first,blobs):
    train = counts(events(first))
    order = sorted(train,key=lambda p:(-train[p],p))[:max(SIZES)]
    require(order==rank(first),'T148 prefix')
    # Counterfactual static 31: same popularity statistic, local ranking.
    homes = [sorted([(l,e) for e in range(384)],key=lambda p:(-train[p],p))[:31] for l in range(40)]
    main = set().union(*homes)
    step = sum(blobs)
    require(step==299151360,'v5 geometry')
    plans = {}
    for k in SIZES:
        chosen = set(order[:k])
        original = sum(blobs[l] for l,_ in chosen)
        gross = k*SOURCE
        for mode in ('overlay','replace'):
            retire = chosen & main if mode=='replace' else set()
            net = gross-sum(blobs[l] for l,_ in retire)
            d = (net+step-1)//step
            evicted = set().union(*[[p for p in layer if p not in retire][-d:] for layer in homes])
            require(d>0 and len(evicted)==40*d and not evicted & retire,'uniform eviction')
            delta = gross-sum(blobs[l] for l,_ in (evicted|retire))
            require(-step<delta<=0,'payload neutrality')
            plans[k,mode] = (evicted-chosen,dict(gross=gross,iq_equivalent=original,retired=len(retire),
                net=net,slack=-delta,uniform_drop=d,displaced=len(evicted-chosen)))
    return order,plans


def displaced(index,keys):
    total = Counter()
    affected = set()
    for p in sorted(keys):
        for i,n,tier in index[p]:
            affected.add(i)
            total.update(groups=1,rows=n)
            total['groups_'+tier] += 1
            total['rows_'+tier] += n
    return dict(total,visits=len(affected))


def budget(ns,selected,victims):
    out = {}
    for us in (25,50):
        premium = 1000*us*selected
        out[us] = dict(no_eviction_loss_pct=100*premium/(premium+ns))
        for b in (3,5):
            left = ns*b/(100-b)-premium
            out[us][b] = dict(remaining_ms=left/1e6,per_victim_group_us=left/victims/1000)
        for spill in (25,50,100):
            added = premium+spill*1000*victims
            out[us]['loss_pct_at_'+str(spill)] = 100*added/(added+ns)
    return out


def main():
    layout,_ = metadata()
    first,full = read('T099',layout)
    order,plans = freeze(first,[r[-1] for r in layout])
    output = dict(storage={k:{m:plans[k,m][1] for m in ('overlay','replace')} for k in SIZES})
    for run in ('T099','T073'):
        if run=='T073':
            first,full = read(run,layout)
        # Other rankings are diagnostics only; no reranking of the frozen selection.
        other = rank(first)
        ns = duration(run,'second')
        base,prefix = sweep(events(full,len(first)),order,ns)
        held = counts(events(full,len(first)))
        hindsight = sorted(held,key=lambda p:(-held[p],p))
        index = defaultdict(list)
        relevant = set.union(*(keys for keys,_ in plans.values()))
        for i,r in enumerate(events(full,len(first))):
            for e,n,t in r['groups']:
                p = (r['layer'],e)
                if p in relevant:
                    index[p].append((i,n,'refill' if t.startswith('refill') else t))
        block = output[run] = dict(reconciled=True,test=base,points={})
        for k in SIZES:
            s = prefix[k]
            chosen = set(order[:k])
            require(sum(held[p] for p in chosen)==s['rows'],'assignment reconciliation')
            ceiling = sum(held[p] for p in hindsight[:k])
            require(ceiling>=s['rows'],'rank check')
            out = block['points'][k] = dict(assigned=s['rows'],groups=s['groups'],visits=s['active'],
                main_groups=s['groups_main'],main_rows=s['rows_main'],ram_groups=s['groups_ram'],
                refill_groups=s['groups_refill'],same_first=len(chosen & set(other[:k])),
                same_second=len(chosen & set(hindsight[:k])),hindsight_rows=ceiling,
                request_local_rows=sum(held[p] for p in other[:k]))
            for mode in ('overlay','replace'):
                victims,_ = plans[k,mode]
                require(not chosen & victims,'victim collision')
                affected = displaced(index,victims)
                out[mode] = dict(displaced=affected,budget=budget(ns,s['groups'],affected['groups']))
    print(json.dumps(output,indent=2))


if __name__=='__main__':
    main()
