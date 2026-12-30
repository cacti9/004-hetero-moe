"""T287. Deterministic stratified anonymous shapes, never trace chronology."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import random
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from ista_keep_spill import HOST,MAX_TT,metadata,read,visit_data,train_ranks,require


def midpoints(hist,k):
    # Strata can include arbitrarily rare shapes. Not a probability sample.
    population=[shape for shape in sorted(hist) for _ in range(hist[shape])]
    return [population[((2*i+1)*len(population))//(2*k)] for i in range(k)]


def summary(rows):
    jobs=sorted(len(g) for _,g in rows)
    nt1=sorted(g.count(1) for _,g in rows)
    widths=sorted(sum(g) for _,g in rows)
    def deciles(values):
        return [values[(len(rows)-1)*i//10] for i in (0,1,5,9,10)]
    return dict(n=len(rows),shapes=len(set(rows)),jobs=deciles(jobs),nt1=deciles(nt1),rows=deciles(widths),
                nt1_ge4=sum(n>=4 for n in nt1),empty=jobs.count(0),multi=sum(max(g,default=0)>1 for _,g in rows),
                mean_jobs=sum(jobs)/len(rows),mean_rows=sum(widths)/len(rows),tt_single=sum(t==1 for t,_ in rows))


def main():
    out=ROOT/'.scratch/T287';pin=(ROOT/'.scratch/T285/aggregate.json').read_bytes()
    require(hashlib.sha256(pin).hexdigest()=='33989e46adb670bb5131affbcf7fe5373a2710f4b3652b8f28e9e464bca9465d','prior')
    prior=json.loads(pin);layout,scopes=metadata();sample=[];stats={};strata=[]
    for run,host in HOST.items():
        expected=prior[run]['policies']['tail'];spill=MAX_TT-host
        first,data=read(run,layout);ranks=train_ranks(first);visits=visit_data(data,len(first))
        strata=[[],[]];ram=Counter();tt=Counter()
        for l in sorted(scopes['iq']):
            for groups,_ in visits[l]:
                routed=[(ranks[l][e],n) for e,n,_ in groups]
                bank=[(r,n) for r,n in routed if spill<=r<spill+48]
                if not bank:continue
                sole=int(sum(r<spill+48 for r,n in routed)==1)
                chosen=max(bank)[1];widths=tuple(sorted(n for r,n in routed if spill+48<=r<MAX_TT))
                require(chosen+sum(widths)<=48 and all(1<=n<=8 for n in (chosen,)+widths),'shape')
                strata[sole].append((chosen,widths));ram[str(len(widths))]+=1;tt[str(chosen)]+=1
        require(dict(ram)==expected['ram_group_histogram'] and dict(tt)==expected['tt_widths'],'reconcile histograms')
        require(len(strata[1])==expected['counts']['clear'] and sum(tt.values())==expected['counts']['dispatch'],'totals')
        for sole,rows in enumerate(strata):
            # Histogram sort first by job count, then TT width, then sorted RAM widths.
            hist=Counter((len(w),t,w) for t,w in rows)
            picked=[(t,w) for _,t,w in midpoints(hist,128)]
            stats[f'{run}-{sole}']=dict(full=summary(rows),sample=summary(picked))
            sample.extend((int(run[1:]),sole,t,len(w),*w) for t,w in picked)
    require(len(sample)==512 and midpoints(Counter([1,2,3,4]),2)==[2,4],'sampling')
    rng=random.Random(287);rng.shuffle(sample)
    with (out/'shapes.txt').open('x') as f:
        for i,row in enumerate(sample):print(i,*row,file=f)
    print(json.dumps(stats,indent=2))


if __name__=='__main__':main()
