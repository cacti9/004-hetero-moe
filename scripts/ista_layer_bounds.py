"""T215 — conditional grouped-service floors; aggregate pair envelopes only."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_layer_homes import EXPERT, HOST, REFERENCE, metadata, visits, require

ROW = 5120*2
FLOP = 2*3*5120*2304
WEIGHTS = dict(BFP8=EXPERT['888'],BFP4=EXPERT['444'],factor=EXPERT['222']+4320*192)
NONWEIGHT = 17960960 # T093 M8 requested bytes excluding weights


def ceildiv(x,y):
    return (x+y-1)//y


def collect(run,layers,layout):
    data = {m:{l:[] for l in layers} for m in ('all','nonmain')}
    n = 0
    for r in visits(run,layout):
        n += 1
        l = r['layer']
        if l not in layers:
            continue
        t = r['ns']
        budget = t['file_done']-t['lookup_end']
        require(budget>0,'nonpositive F')
        for mode,block in data.items():
            rows = [c for _,c,tier in r['groups'] if mode=='all' or tier!='main']
            if rows:
                g,y = len(rows),sum(rows)
                w = r['rows']
                require(max(rows)<=w and y<=g*8 and y<=w*6,'multiplicity')
                block[l].append((g,y,w,budget))
    require(n==(24920 if run=='T099' else 57600),'visit reconciliation')
    return data


def quantiles(seq):
    seq = sorted(seq)
    return {f'p{p}':seq[ceildiv(len(seq)*p,100)-1] for p in (50,90,95)}


def needs(records):
    # Each resource alone: bytes/ns = GB/s, operations/(1000 ns) = TFLOP/s.
    fields = ['F_us_per_group','tx','compact_rx','padded_rx','useful_T','M8_T',*WEIGHTS]
    demand = {k:[] for k in fields}
    sums = Counter()
    for g,y,w,f in records:
        sums.update(groups=g,rows=y,width=w,F_ns=f)
        for k,x in zip(fields,[f/1000/g,ROW*w/f,ROW*y/f,ROW*g*8/f,
                               FLOP*y/f/1000,FLOP*8*g/f/1000,*(g*s/f for s in WEIGHTS.values())]):
            demand[k].append(x)
    return dict(totals=sums,thresholds={k:quantiles(v) for k,v in demand.items()})


def score(records,size):
    # Single read per weight byte; optimistic streaming max vs staged pipeline.
    scores = Counter(active=len(records))
    for g,y,w,f in records:
        def record(key,ns):
            scores[key+'_ns'] += ns
            scores[key+'_fit'] += int(ns<=f)
            scores[key+'_excess_ns'] += max(0,ns-f)
        weight = size*g
        useful = ceildiv(FLOP*y,1000*40)
        padded = ceildiv(FLOP*8*g,1000*40)
        x = ROW*w
        compact = ROW*y
        m8 = ROW*8*g
        tx = ceildiv(x,3)
        rx = ceildiv(compact,3)
        rx8 = ceildiv(m8,3)
        for rate in (100,200,400):
            d = ceildiv(weight,rate)
            record(f'weight{rate}',d)
            record(f'ideal{rate}',max(d,useful,tx,rx))
            record(f'staged{rate}',tx+max(d,padded)+rx)
        d = ceildiv(weight,200)
        core = max(d,padded)
        record('pad200',tx+core+rx8)
        record('slow_link',x+core+compact)
        record('fast_link',ceildiv(100*x,393)+core+ceildiv(100*compact,393))
        for tflops in (2,5,10):
            record(f'math{tflops}',tx+max(d,ceildiv(FLOP*8*g,1000*tflops))+rx)
        record('pad_both',ceildiv(ROW*8,3)+core+rx8)
        record('M8_requests',tx+max(ceildiv(weight+NONWEIGHT*g,200),padded)+rx8)
        record('M8_requests_fixed',tx+max(ceildiv(weight+NONWEIGHT*g,200),padded)+rx8+50000)
        require(0<useful<=padded and compact<=m8,'traffic ordering')
    return scores


def fields(stat):
    n = stat['active']
    return {k:(100*v/n if k.endswith('_fit') else v) for k,v in stat.items()}


def main():
    layout,scopes = metadata()
    layers = sorted(scopes['iq'])
    pairs = list(combinations(layers,2))
    require(len(pairs)==120 and WEIGHTS['factor']==11888640,'geometry')
    output = dict(bytes_per_group=WEIGHTS,per_row_flops=FLOP,layer_pairs=len(pairs))
    for run in HOST:
        result = output[run] = dict(reconciled=True)
        records = collect(run,layers,layout)
        for mode,block in records.items():
            ref = block[REFERENCE[0]]+block[REFERENCE[1]]
            out = result[mode] = needs(ref)
            expected = {'T099':{'all':(23208,28524),'nonmain':(12735,14550)},
                        'T073':{'all':(58317,70356),'nonmain':(30401,34308)}}
            require((out['totals']['groups'],out['totals']['rows'])==expected[run][mode],'T202 groups')
            for fmt,size in WEIGHTS.items():
                by_layer = {l:score(vis,size) for l,vis in block.items()}
                pairscores = {}
                for a,b in pairs:
                    s = by_layer[a].copy()
                    s.update(by_layer[b])
                    for field in ('fit','excess_ns','ns'):
                        seq = [s[k+'_'+field] for k in ('weight200','ideal200','staged200','pad200','M8_requests','M8_requests_fixed')]
                        require(seq==sorted(seq,reverse=field=='fit'),'bound nesting')
                    pairscores[a,b] = fields(s)
                ranges = {}
                for key in pairscores[REFERENCE]:
                    vals = [s[key] for s in pairscores.values()]
                    ranges[key] = dict(low=min(vals),high=max(vals))
                out[fmt] = dict(reference=pairscores[REFERENCE],ranges=ranges)
    print(json.dumps(output,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
