"""T202: pair-invariant one-card storage and frozen complete-layer timing screen."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_exclusive import BUDGET, EXPERT, HOST, metadata, padded, require, ROOT, shadow, v2

# T105 staged ns/group, next measured row count in 1,2,4,8.
COST = {'p50':(390623,392784,397563,407903),'p95':(408673,398764,406444,418314)}
REFERENCE = (0,4)
BLOB = 6912000


def visits(run,layout):
    base = ROOT/'.scratch'/run/'on'
    paths = [base/f'{p}.jsonl' for p in ('first','second')]
    extra = None
    if run=='T099':
        data,extra = shadow.load(base/'trace/ista-shadow.bin')
        require(shadow.summarize(data,extra,paths)['timings_matched'],'T099 counters')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        summary = v2.summarize(data)
        v2.reconcile(summary,paths)
        require(summary['server_counters_matched'],'T073 counters')
    phase = 0
    for i,r in enumerate(v2.records(data)):
        items = r['groups']
        require(all(t in ('main','ram','refill_ready','refill_pending') for _,_,t in items),'unsupported tier')
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra,i*shadow.EXTRA.size)
            mask = sum(1<<j for j,(_,_,t) in enumerate(items) if t.startswith('refill'))
            require(fields[11]==layout[r['layer']][-1] and fields[0]==mask,'preview or layout mismatch')
        if phase==1:
            yield r
        phase += int(r['terminal'])
    require(phase==2,'request split')


def charge(stat,r,mode):
    t = r['ns']
    active = [(n,owner) for _,n,owner in r['groups'] if mode=='all' or owner!='main']
    count = len(active)
    stat['visits'] += 1
    stat[f'len{count}'] += 1
    if not count:
        require(not t['wait_ns'],'unexpected wait')
        return
    drain = t['drained']-t['lookup_end']
    file = t['file_done']-t['lookup_end']
    stat.update(active=1,groups=count,rows=sum(n for n,_ in active),over2=int(count>2),
                wait_ns=t['wait_ns'],wait_visits=int(t['wait_ns']>0),drain_ns=drain,file_ns=file)
    for n,owner in active:
        tier = 'refill' if owner.startswith('refill') else owner
        stat[tier+'_groups'] += 1
        stat[tier+'_rows'] += n
    for label,prices in COST.items():
        cost = sum(prices[(n-1).bit_length()] for n,_ in active)
        stat[label+'_ns'] += cost
        for name,deadline in [('D',drain),('F',file)]:
            stat[label+name+'_fit'] += int(cost<=deadline)
            stat[label+name+'_excess_ns'] += max(0,cost-deadline)


def pair(a,b):
    stat = a.copy()
    stat.update(b)
    hist = [stat.pop(f'len{i}',0) for i in range(49)]
    require(sum(hist)==stat['visits'] and sum(hist[1:])==stat['active'] and
            sum(i*x for i,x in enumerate(hist))==stat['groups'],'visit histogram')
    require(stat['groups']==sum(stat[t+'_groups'] for t in ('main','ram','refill')),'groups')
    stat['mean_groups'] = stat['groups']/stat['visits']
    stat['active_pct'] = 100*stat['active']/stat['visits']
    stat['over2_pct'] = 100*stat['over2']/stat['visits']
    for pct in (50,95,100):
        stat[f'groups_p{pct}'] = next(i for i in range(49) if sum(hist[:i+1])*100>=pct*stat['visits'])
    for label in COST:
        for name in ('D','F'):
            field = label+name+'_fit'
            stat[field+'_pct'] = 100*stat[field]/stat['active']
    return stat


def main():
    layout,scopes = metadata()
    layers = sorted(scopes['iq'])
    pairs = list(combinations(layers,2))
    require(len(pairs)==120 and REFERENCE in pairs and all(layout[l][-1]==BLOB for l in layers),'IQ geometry')
    used = 2*384*EXPERT['888']
    require(used<=min(BUDGET,30*2**30),'card fit')
    out = dict(pairs=len(pairs),used_bytes=used,residual_bytes=BUDGET-used,
               gross_relief={h:dict(occupied=2*BLOB*h,padded_keep_spare=2*(padded(BLOB*(h+1))-padded(BLOB)),
                                    padded_drop_slab=2*padded(BLOB*(h+1))) for h in (204,217,220,222,223)})
    for run in HOST:
        stats = {mode:{l:Counter() for l in layers} for mode in ('all','nonmain')}
        test = Counter()
        for r in visits(run,layout):
            test.update(visits=1,groups=len(r['groups']),wait_ns=r['ns']['wait_ns'],
                        refill_groups=sum(t.startswith('refill') for _,_,t in r['groups']))
            l = r['layer']
            if l in layers:
                for mode,block in stats.items():
                    charge(block[l],r,mode)
        require((test['visits'],test['refill_groups'])==((24920,7015) if run=='T099' else (57600,14753)),'T101 totals')
        result = out[run] = dict(test=test,reconciled=True)
        for l in layers:
            a,b = stats['all'][l],stats['nonmain'][l]
            require(a['visits']*40==test['visits'] and a['groups']==b['groups']+a['main_groups'] and
                    a['rows']==b['rows']+a['main_rows'] and a['wait_ns']==b['wait_ns'],'mode reconciliation')
        for mode,block in stats.items():
            cells = {p:pair(block[p[0]],block[p[1]]) for p in pairs}
            result[mode] = dict(reference=cells[REFERENCE],ranges={})
            for field in set.union(*(set(c) for c in cells.values())):
                values = [c[field] for c in cells.values()]
                result[mode]['ranges'][field]=dict(low=min(values),high=max(values))
    print(json.dumps(out,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
