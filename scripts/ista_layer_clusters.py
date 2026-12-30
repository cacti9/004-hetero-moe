"""T225: fixed logical sharing domains, exact T134 pair / T104 singleton wave slices."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_layer_traffic import (ROW,X,H,WEIGHTS,REFERENCE,HOST,metadata,require,collect,
                                ceildiv,q90,unit,waves)

SIZES = {'core':1,'row':11,'two_rows':22,'wave':110}
W = WEIGHTS['BFP4']


def schedule(pair,span):
    # T134 resets logical core ordinal at every launch. One X for both experts;
    # separate hidden operand per expert even if a cluster straddles the split.
    result = []
    cursor = Counter()
    for stage,n,distinct in waves(pair):
        if stage=='bridge':
            result.append(dict(stage=stage,owners=n,dram=n*3*512,forward=0,inject=0,
                               reads=0,flop_110=0,max_fan=0,logical_unicast_hops=0))
            continue
        gu = stage=='gu'
        payload = X if gu else H
        blocks = {}
        for i in range(n):
            expert = 0 if gu else (cursor[stage]+i)//160
            blocks.setdefault((i//span,expert),[]).append(i)
        cursor[stage] += n
        require(len(set(e for _,e in blocks))==(1 if gu else distinct),'operand slicing')
        hops = 0
        for members in blocks.values():
            first = members[0]
            hops += sum(abs(i%11-first%11)+abs(i//11-first//11) for i in members[1:])
        reads = len(blocks)
        extra = (n-reads)*payload
        require(extra+reads*payload==n*payload,'fanout conservation')
        result.append(dict(stage=stage,owners=n,reads=reads,
            dram=n*(W//3//(72 if gu else 160)+512)+reads*payload,
            forward=extra,inject=sum(len(v)>1 for v in blocks.values())*payload,
            flop_110=110*2*8*32*(5120 if gu else 2304),max_fan=max(map(len,blocks.values()))-1,
            logical_unicast_hops=hops*payload))
    base = sum(w['dram']+w['forward'] for w in result)
    require(base==unit(pair,W,'owners',200,40)[0],'T220 owner bytes')
    if span in (1,110):
        cmp = unit(pair,W,'both' if span==110 else 'owners',200,40)
        require(sum(w['dram'] for w in result)==cmp[0] and timing(result)==cmp[1],'T220 extremes')
    return result


def timing(sched,N=None,serialized=False):
    total = 0
    for w in sched:
        memory = ceildiv(w['dram'],200)
        math = ceildiv(w['flop_110'],40000)
        fan = 0 if N is None else ceildiv(w['forward'],N)
        total += max(memory,math)+fan if serialized else max(memory,math,fan)
    return total


def stats(records,plans,N=None,serialized=False):
    pair,tail = plans
    pp,pt = (timing(t,N,serialized) for t in plans)
    headroom=[]
    c = Counter()
    for g,r,w,f in records:
        pairs,single = divmod(g,2)
        nw = pairs*8+single*5
        cost = ceildiv(w*ROW,3)+pp*pairs+pt*single+ceildiv(r*ROW,3)
        headroom.append((cost-f)/nw)
        c.update(active=1,waves=nw,groups=g,pairs=pairs,singles=single)
        for us in (0,1,5):
            duration = cost + us*1000*nw
            c[f'fit{us}'] += int(duration<=f)
            c[f'cost{us}_ns'] += duration
            c[f'excess{us}_ns'] += max(0,duration-f)
    require(c['fit0']>=c['fit1']>=c['fit5'],'overhead ordering')
    c['wave_ns_at_90pct'] = -q90(headroom)
    c['wave_ns_at_50pct'] = -sorted(headroom)[ceildiv(len(headroom),2)-1]
    return c


def summarize(plan):
    return dict(slices=plan,x_reads=sum(w['reads'] for w in plan if w['stage']=='gu'),
                h_reads=sum(w['reads'] for w in plan if w['stage']=='down'),
                max_fan=max(w['max_fan'] for w in plan),
                **{k:sum(w[k] for w in plan) for k in ('dram','forward','inject','logical_unicast_hops')})


def main():
    layout,_ = metadata()
    plans = {name:(schedule(True,size),schedule(False,size)) for name,size in SIZES.items()}
    out = dict(design={name:dict(pair=summarize(p),tail=summarize(t)) for name,(p,t) in plans.items()})
    for run in HOST:
        out[run] = {}
        for mode,data in collect(run,REFERENCE,layout).items():
            records = data[0]+data[4]
            block = out[run][mode] = {}
            for name,sched in plans.items():
                arm = block[name] = {'free':stats(records,sched)}
                for n in (100,200,400,800):
                    arm[f'overlap{n}'] = stats(records,sched,n)
                    arm[f'add{n}'] = stats(records,sched,n,True)
                    require(arm['free']['cost0_ns']<=arm[f'overlap{n}']['cost0_ns']<=arm[f'add{n}']['cost0_ns'],'NoC ordering')
            expected = (23208,12735) if run=='T099' else (58317,30401)
            require(block['core']['free']['groups']==expected[int(mode=='nonmain')],'T202 reconciliation')
    print(json.dumps(out,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
