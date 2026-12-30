"""T220. CPU-only replay of T134 pairs/T104 tails; no per-visit output."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_layer_bounds import (ROW, FLOP, WEIGHTS, NONWEIGHT, REFERENCE,
                               HOST, metadata, collect, require, ceildiv)

X,H = 160*512,72*512
BASE_X,BASE_H = 144*X,160*H
FIXED = 2*H+3*H+X # GU writes, bridge reads/writes, down writes
require(BASE_X+BASE_H+FIXED==NONWEIGHT and 2*(WEIGHTS['BFP8']+NONWEIGHT)==111124480,'T134 traffic')
REUSE = ('owners','Xwave','Hwave','both','retained')


def waves(pair):
    # T134 owner order: AG AU BG BU | AH BH | AD BD. T104 tail has separate G and U.
    for phase,n,span in [('gu',144,110 if pair else 72),('bridge',72,110),('down',160,110)]:
        for i in range(0,n*(1+pair),span):
            end = min(n*(1+pair),i+span)
            yield phase,end-i,1+(end-1)//n-i//n


@lru_cache(None)
def unit(pair,size,model,B,P):
    traffic = work = floor = no_overlap = 0
    n_wave = 0
    for phase,n,owners in waves(pair):
        n_wave += 1
        if phase=='gu':
            A = n*X if model in ('owners','Hwave') else X
            if model=='retained':
                A = 0 # one X per visit accounted outside
            data = A+n*(size//3//72+512)
            per_core = 2*8*32*5120
        elif phase=='down':
            A = n*H if model in ('owners','Xwave') else owners*H
            if model=='retained':
                A = n*H//160 # amortize one hidden fetch per expert across its waves
            data = A+n*(size//3//160+512)
            per_core = 2*8*32*2304
        else:
            data = n*3*512
            per_core = 0 # no nonlinear compute charged
        traffic += data
        work += n*per_core
        # Conditional on evenly split P across 110 cores; even an underfull wave
        # occupies one per-core critical path. No overlap across workloads.
        floor += max(ceildiv(data,B),ceildiv(110*per_core,P*1000))
        no_overlap += ceildiv(data,B)+ceildiv(110*per_core,P*1000)
    require(work==(1+pair)*8*FLOP and n_wave==(8 if pair else 5),'wave geometry')
    if model=='owners':
        require(traffic==(1+pair)*(size+NONWEIGHT),'owner sum')
    if model=='both':
        require(traffic==(1+pair)*(size+FIXED+2*H)+(3 if pair else 2)*X,'multicast sum')
    return traffic,floor,no_overlap


def q90(seq):
    q = sorted(seq)[ceildiv(9*len(seq),10)-1]
    return None if q==float('inf') else q


def replay(visits,size,model='owners',link='compact',B=200,P=40,wave_ns=0):
    s = Counter()
    required,cap = [],[]
    for g,r,w,f in visits:
        pairs,tail = divmod(g,2)
        nw = 8*pairs+5*tail
        traffic,core,no_overlap = [pairs*a+tail*b for a,b in zip(unit(True,size,model,B,P),unit(False,size,model,B,P))]
        if model=='retained':
            traffic += X
            core += ceildiv(X,B)
            no_overlap += ceildiv(X,B)
        # Pair and singleton payloads both pad to 8, not 32 rows. In the compact
        # variant use shared w rows once, paid without guessing union positions.
        tx = dict(pair=(pairs+tail)*X,visit=X,T215=w*ROW,compact=w*ROW)[link]
        rx = r*ROW if link=='compact' else g*X
        host = ceildiv(tx,3)+ceildiv(rx,3)
        compute = ceildiv(g*8*FLOP,1000*P)
        mem = ceildiv(traffic,B)
        ideal = max(mem,compute,ceildiv(tx,3),ceildiv(rx,3))
        staged = host+max(mem,compute)
        serial = host+core+nw*wave_ns
        summed = host+no_overlap+nw*wave_ns
        require(ideal<=staged<=serial<=summed,'floor ordering')
        required.append(traffic/(f-host) if f>host else float('inf'))
        # Available nonweight request budget per expert once payload and weight
        # stream are charged. Negative: weight-only fails. 90% need this or more.
        cap.append(size-B*(f-host)/g)
        s.update(active=1,groups=g,pairs=pairs,tails=tail,waves=nw,traffic=traffic,tx=tx,rx=rx)
        for scenario,ns in [('ideal',ideal),('staged',staged),('serial',serial),('summed',summed)]:
            s[scenario+'_fit'] += ns<=f
            s[scenario+'_ns'] += ns
            s[scenario+'_excess_ns'] += max(0,ns-f)
    return dict(s,required_GBps_p90=q90(required),nonweight_allowance_B_p90fit=-q90(cap))


def main():
    layout,_ = metadata()
    out = {}
    for run in HOST:
        blocks = collect(run,REFERENCE,layout)
        out[run]={}
        for mode,block in blocks.items():
            records = block[0]+block[4]
            cell = out[run][mode] = {}
            for fmt,size in WEIGHTS.items():
                scenarios = cell[fmt] = {name:replay(records,size,name) for name in REUSE}
                for transport in ('pair','visit','T215'):
                    scenarios[transport]=replay(records,size,link=transport)
                for B in (100,400):
                    for model in ('owners','both'):
                        scenarios[f'{model}_{B}']=replay(records,size,model,B=B)
                for P in (5,10):
                    scenarios[f'both_P{P}']=replay(records,size,'both',P=P)
                for us in (2,5,10):
                    scenarios[f'both_wave{us}']=replay(records,size,'both',wave_ns=us*1000)
                require(scenarios['owners']['traffic']==scenarios['pair']['traffic'] and
                        scenarios['both']['traffic']<=scenarios['Xwave']['traffic']<=scenarios['owners']['traffic'],'traffic ladder')
                if fmt=='BFP8':
                    require(scenarios['owners']['groups']=={'T099':{'all':23208,'nonmain':12735},
                             'T073':{'all':58317,'nonmain':30401}}[run][mode],'T202 counters')
                    require(scenarios['pair']['tx']==X*(scenarios['pair']['pairs']+scenarios['pair']['tails']),'M8 writes')
    print(json.dumps(out,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
