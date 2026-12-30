"""T088: fixed observed routes, one serial TT lane per layer, no export of IDs."""
import sys, math, json, csv, argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ista_refill_replay as replay
from ista_refill_replay import BASE, ROOT, decode


def costs():
    # Largest observed p50 across row counts, plus padded M8 paired host echo.
    times=[]
    for n in [1,2,4,8]:
        root=ROOT/f'.scratch/T086/authorized-expert-m8/r{n}'
        with (root/'paired-ns.csv').open() as f:
            rows=list(csv.DictReader(f))
        decode.require(len(rows)==200 and all(int(r['trial'])==i for i,r in enumerate(rows)), 'pairs')
        times.append(sorted(int(r['m8']) for r in rows)[99])
    return max(times)+replay.COMPACT[8]


def evaluate(visits, misses, resident, mode, ns):
    # Each tuple: selected unique experts, original slack to drain, eligible wait.
    jobs=[]
    if mode=='exclusive':
        # No credit: counterfactual home and eviction policy unknown.
        for l,ids,slack in visits:
            n=sum(e in resident[l] for e in ids)
            if n: jobs.append((n,slack,0))
    else:
        for l,ids,_,slack,wait,_ in misses:
            n=sum(e in resident[l] for e in ids)
            if not n or (mode=='complete' and n!=len(ids)): continue
            jobs.append((n,slack,wait if n==len(ids) else 0))
    groups=sum(j[0] for j in jobs)
    assert all(n>0 and slack>=0 and wait>=0 for n,slack,wait in jobs)
    demand=sorted(n*ns for n,_,_ in jobs)
    return dict(groups=groups,visits=len(jobs),eligible_wait_s=sum(w for _,_,w in jobs)/1e9,
                demand_p95_us=demand[math.ceil(len(jobs)*.95)-1]/1e3,
                service_s=[sum(max(0,n*ns-f*s) for n,s,_ in jobs)/1e9 for f in (0,.5,1)],
                fits_positive=sum(w>=n*ns for n,_,w in jobs),positive=sum(w>0 for _,_,w in jobs))


def main():
    p=argparse.ArgumentParser()
    overrides=p.add_mutually_exclusive_group()
    overrides.add_argument('--service-us',type=float,help='Override per-expert staged cost for sensitivity analysis')
    overrides.add_argument('--staged-range',action='store_true',help='T091 min/max observed medians and worst observed p95 as fixed-cost scenarios')
    args=p.parse_args()
    ns=costs() if args.service_us is None else 1000*args.service_us
    scenarios={}
    if args.staged_range:
        base=ROOT/'.scratch/T087/authorized-expert-staged'
        decode.require('ALL FOUR MATCHED EXPERT CASES PASSED' in (base/'sequence.log').read_text(),'T091 gates')
        med=[]; tails=[]
        for n in (1,2,4,8):
            with (base/f'r{n}/paired-ns.csv').open() as f: pairs=list(csv.DictReader(f))
            decode.require(len(pairs)==200 and all(int(x['trial'])==i for i,x in enumerate(pairs)), 'T091 pairs')
            staged=sorted(int(x['staged']) for x in pairs)
            med.append(staged[99]); tails.append(staged[189])
        scenarios={'low_median':min(med),'high_median':max(med),'high_p95':max(tails)}
    decode.require(math.isfinite(ns) and ns>0,'cost')
    data=decode.load(BASE/'trace/ista-v2.bin')
    summary=decode.summarize(data)
    decode.reconcile(summary,[BASE/f'{p}.jsonl' for p in ('first','second')])
    events=decode.records(data)
    freq,refill=replay.train(events)
    stats,visits,misses=replay.test_data(events)
    orig=json.loads((ROOT/'.scratch/T075/replay.json').read_text())
    decode.require(stats==orig['test'] and len(visits)==40*summary['requests'][1]['windows'],'split')
    out={'service_us':ns/1e3}
    for policy in ('cold','refill'):
        order=replay.rank(75,policy,freq,refill)
        for k in (130,145):
            res=[set(x[:k]) for x in order]
            cases={m:evaluate(visits,misses,res,m,ns) for m in ('any','complete','exclusive')}
            old=orig['mirror'][policy][str(k)]
            assert cases['any']['groups']==old['groups'] and cases['complete']['visits']==old['all']
            assert cases['any']['eligible_wait_s']==cases['complete']['eligible_wait_s']==old['all_wait_ns']/1e9
            if policy=='cold': assert cases['exclusive']['groups']==orig['static_cold'][str(k)]['groups']
            out[f'{policy}-{k}']=cases
            for key,charge in scenarios.items():
                out.setdefault(key,{'service_us':charge/1e3})[f'{policy}-{k}']={m:evaluate(visits,misses,res,m,charge) for m in cases}
    print(json.dumps(out,indent=2))

if __name__=='__main__': main()
