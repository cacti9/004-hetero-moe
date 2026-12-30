"""T148: fixed hot FP4 subset exposure, stock decode clocks only. No weight inputs."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_static_frontier import read, metadata, ROOT, COST, require, v2, EXPERT

LIMIT = 64
SOURCE = 3*5120*2304*17//32
BANDS = (1,3,5,10)
PRICES = ('serial','half','gpu25','gpu50')


def duration(run,phase):
    path = ROOT/'.scratch'/run/'on'/f'{phase}.jsonl'
    t, = [r['server_timings'] for r in map(json.loads,path.read_text().splitlines()) if r.get('kind')=='stream']
    require(t['predicted_ms']>0,'clock')
    return round(t['predicted_ms']*1e6)


def events(data,skip=0):
    for i,r in enumerate(v2.records(data)):
        if i*v2.SIZE>=skip:
            yield r


def rank(first):
    freq = Counter()
    for r in events(first):
        for e,rows,_ in r['groups']:
            freq[r['layer'],e] += rows
    return sorted(freq,key=lambda k:(-freq[k],k))[:LIMIT]


def sweep(records,keys,ns):
    # Internal sparse visit index; output only aggregate counters by prefix size.
    keep = set(keys)
    occurrences = defaultdict(list)
    base = Counter(decode_ns=ns)
    for i,r in enumerate(records):
        t = r['ns']
        base['visits'] += 1
        require(sum(n for _,n,_ in r['groups'])==6*r['rows'],'row assignments')
        for tier in {'refill' if t.startswith('refill') else t for _,_,t in r['groups']}:
            base['visits_'+tier] += 1
        for e,n,tier in r['groups']:
            base.update(groups=1,rows=n)
            tier = 'refill' if tier.startswith('refill') else tier
            base['groups_'+tier] += 1
            base['rows_'+tier] += n
            key = r['layer'],e
            if key in keep:
                occurrences[key].append((i,n,tier,t['drained']-t['lookup_end'],t['file_done']-t['lookup_end']))
    work = Counter()
    owners = set()
    s = Counter({k:0 for k in (*PRICES,'active','groups','rows','t105','over_file','excess_ns')})
    for tier in ('main','ram','refill'):
        for metric in ('groups','rows','visits'):
            s[metric+'_'+tier] = 0
    out = [dict(s)]
    for k,key in enumerate(keys,1):
        for i,n,tier,drain,file in occurrences[key]:
            before = work[i]
            after = before+330000
            work[i] = after
            s.update(groups=1, rows=n, active=int(before==0), serial=330000, gpu25=25000,gpu50=50000,
                     half=max(0,after-drain//2)-max(0,before-drain//2),
                     over_file=int(before<=file<after),excess_ns=max(0,after-file)-max(0,before-file),
                     t105=COST['T105'][(n-1).bit_length()])
            s['groups_'+tier] += 1
            s['rows_'+tier] += n
            if (i,tier) not in owners:
                owners.add((i,tier))
                s['visits_'+tier] += 1
        require(sum(s['groups_'+t] for t in ('main','ram','refill'))==s['groups'],'tier accounting')
        require(s['active']==len(work) and 0<=s['half']<=s['serial'],'overlap accounting')
        require(all(s[m]>=out[-1][m] for m in PRICES),'prefix monotonicity')
        out.append(dict(s))
    return base,out


def select(ns,rows):
    # Hold throughput fraction >= (100-b)/100 at fixed generated length.
    return {mode:{b:max(k for k,r in enumerate(rows) if r[mode]*(100-b)<=ns*b)
                  for b in BANDS} for mode in PRICES}


def main():
    layout,_ = metadata()
    output = {}
    for run in ('T099','T073'):
        first,full = read(run,layout)
        keys = rank(first)
        train,cost = sweep(events(first),keys,duration(run,'first'))
        plans = select(train['decode_ns'],cost)
        test,observed = sweep(events(full,len(first)),keys,duration(run,'second'))
        ns = test['decode_ns']
        for mode in PRICES:
            require(all(cost[k][mode]*(100-b)<=train['decode_ns']*b and
                        (k==LIMIT or cost[k+1][mode]*(100-b)>train['decode_ns']*b)
                        for b,k in plans[mode].items()),'train cap')
        chosen = {1,4,16,LIMIT}.union(*(p.values() for p in plans.values()))
        summaries = {}
        for k in sorted(chosen):
            s = observed[k]
            g = s.get('groups',0)
            summaries[k] = dict(source_bytes=SOURCE*k,tt4_bytes=EXPERT['444']*k,tt8_bytes=EXPERT['888']*k,
                train=cost[k],test=s,loss_pct={m:100*s.get(m,0)/(ns+s.get(m,0)) for m in (*PRICES,'t105')},
                allowed_delta_us={b:ns*b/(100-b)/g/1000 for b in BANDS} if g else {})
        output[run] = dict(reconciled=True,train=train,test=test,prefixes=plans,points=summaries)
    print(json.dumps(output,indent=2))


if __name__=='__main__':
    main()
