"""T284: validate the balanced workload and summarize paired wall times (µs)."""
import csv
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
from hashlib import sha256
from math import ceil

ROOT=Path(__file__).resolve().parents[2]/'.scratch/T284'


def need(ok):
    if not ok: raise ValueError('bad experiment')


def dist(ds):
    ss=sorted(ds);n=len(ss)
    return [round(x,3) for x in (ss[ceil(n*.05)-1],median(ss),ss[ceil(n*.95)-1])]


def main():
    seal=(ROOT/'raw.sha256').read_bytes()
    need(sha256(seal).hexdigest()=='dbf3adb7e30151793802af12cc5f659671f82940d4769e6c0c4c858138558ad2')
    for line in seal.decode().splitlines():
        pin,name=line.split('  ');need(sha256(Path(name).read_bytes()).hexdigest()==pin)
    md=(ROOT/'data/metadata.txt').read_text().splitlines()
    need(md[-1]=='status=PASS' and 'mode=full' in md and 'workers=15 caller=1 affinity=All' in md)
    need(sum(x.startswith('task=') for x in md)==16 and 'eviction_sink=335232000' in md)
    with (ROOT/'data/timer-control.csv').open() as f:
        control=[int(r['elapsed_ns']) for r in csv.DictReader(f)]
        need(len(control)==10000 and min(control)>=0);print('clock p5,50,95 ns',dist(control))
    rows=defaultdict(dict);hashes={};order=defaultdict(list);previous=None
    with (ROOT/'data/raw.csv').open() as f:
        for i,row in enumerate(csv.DictReader(f)):
            seq,p,g,r,phase,v,pos,a,jobs,ids,removed,ns,digests=row.values()
            r,v,pos,a,jobs,ns=map(int,(r,v,pos,a,jobs,ns))
            need(int(seq)==i and p in ('blocked','matched') and g in ('rotating','hot') and phase in ('warmup','measure'))
            need(0<=r<4 and 0<=v<(32 if phase=='warmup' else 256) and 0<=a<4 and jobs==6-a and ns>0 and pos in range(4))
            deleted={(v+k)%6 for k in range(a)}
            need(':'.join(map(str,sorted(deleted)))==removed)
            target=[j if g=='hot' else 6+(v*6+j)%96 for j in range(6) if j not in deleted]
            need(list(map(int,ids.split(':')))==target)
            for idx,h in zip(target,digests.split(':'),strict=True):need(hashes.setdefault(idx,h)==h)
            phase_id=int(phase=='measure')
            k=(int(p=='blocked'),int(g=='rotating'),r)+((pos,phase_id,v) if p=='blocked' else (phase_id,v,pos))
            need(previous is None or k>previous);previous=k
            order[p,g,r,phase,v].append(a)
            if phase_id:
                key=(r,v);bucket=rows[p,g][key] if key in rows[p,g] else rows[p,g].setdefault(key,{})
                need(a not in bucket);bucket[a]=(ns/1e3,pos)
    need(i+1==18432 and len(hashes)==len(set(hashes.values()))==102 and len(order)==4608)
    for arms in order.values():need(sorted(arms)==[0,1,2,3])
    for (p,g),data in rows.items():
        need(len(data)==1024);print(p,g)
        for a in range(4):
            need(Counter(x[a][1] for x in data.values())==Counter({j:256 for j in range(4)}))
            print('T',6-a,dist([x[a][0] for x in data.values()]))
        for a,b in [(0,1),(0,2),(0,3),(1,2),(2,3)]:
            delta=lambda x:x[a][0]-x[b][0]
            ds=[delta(x) for x in data.values()]
            print('saving',6-a,6-b,dist(ds),'nonpositive',sum(d<=0 for d in ds),
                  'rounds',[round(median(delta(x) for (r,_),x in data.items() if r==t),2) for t in range(4)],
                  'larger first/last',[round(median(delta(x) for x in data.values() if (x[a][1]<x[b][1])==first),2) for first in (True,False)])
        for a in range(4):
            print('by order',6-a,[round(median(x[a][0] for x in data.values() if x[a][1]==pos),2) for pos in range(4)])


if __name__=='__main__':main()
