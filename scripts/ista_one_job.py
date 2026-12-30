"""T285. Train placement under a one-job service cap; freeze before second request."""
import json
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_keep_spill import read,visit_data,train_ranks,plan,metadata,MAX_TT,HOST,SIZE,BUDGET,require,CHARGES


def placements(first,rank,end,d=48):
    cases=[set() for _ in range(end)];single=Counter()
    for i,(groups,_) in enumerate(first):
        file=[rank[e] for e,_,_ in groups if rank[e]<end]
        if len(file)==1:single[file[0]]+=1
        for r in file:cases[r].add(i)
    pool=set(range(end));covered=set();selected=set()
    for _ in range(d):
        best=max(pool,key=lambda r:(len(cases[r]-covered),r))
        covered.update(cases[best]);selected.add(best);pool.remove(best)
    return dict(tail=set(range(end-d,end)),cover=selected,
                singleton=set(sorted(range(end),key=lambda r:(single[r],r),reverse=True)[:d]))


def score(visits,ranks,banks,scope,end):
    count=Counter();sizes=Counter();wide=Counter()
    for l in sorted(scope):
        for groups,_ in visits[l]:
            work=[(ranks[l][e],n) for e,n,_ in groups]
            ram=[n for r,n in work if end<=r<MAX_TT]
            file=[(r,n) for r,n in work if r<end]
            on_card=[(r,n) for r,n in file if r in banks[l]]
            count.update(visits=1,all_groups=len(work),ram=len(ram),file=len(file),file_active=bool(file),
                         single=len(file)==1,unlimited=len(on_card),fallback=max(len(on_card)-1,0),
                         unlimited_clear=bool(file) and len(file)==len(on_card),
                         contention=len(on_card)>1,remain=len(file)-int(bool(on_card)))
            if not on_card:continue
            _,n=max(on_card);initial=sum(k==1 for k in ram);only=initial==len(ram)
            t=CHARGES['median'][(n-1).bit_length()]
            count.update(dispatch=1,tt_rows=n,tt_ns=t,clear=len(file)==1,
                         nt1_ge3=initial>=3,nt1_ge4=initial>=4,
                         nt1_only=only,observed_size=only and 3<=initial<=6,
                         strict_6v5=len(file)==n==1 and only and initial==5,
                         clear_ge4=len(file)==1 and initial>=4)
            sizes[len(ram)]+=1;wide[n]+=1
    require(count['unlimited']==count['dispatch']+count['fallback'] and count['remain']+count['dispatch']==count['file'],'conservation')
    return dict(counts=count,ram_group_histogram=sizes,tt_widths=wide)


def main():
    # Known small optimum: two distinct groups with a redundancy tie, plus one singleton.
    toy=[([(0,1,'ram'),(1,1,'ram')],0), ([(2,1,'ram')],0)]
    require(placements(toy,{i:i for i in range(4)},4,2)==dict(tail={2,3},cover={2,1},singleton={2,3}),'ties')
    layout,scopes=metadata();scope=scopes['iq'];require(len(scope)==16,'scope')
    ref=json.loads((Path(__file__).resolve().parents[1]/'.scratch/T175/aggregate.json').read_bytes())
    out={}
    for name,h in HOST.items():
        end=MAX_TT-h+48
        first,data=read(name,layout);ranks=train_ranks(first);a=visit_data(first)
        _,ledger=plan([row[-1] for row in layout],scope,h,48,'tail')
        require(ledger['slots']==768 and ledger['device_bytes']==768*SIZE<=BUDGET and ledger['padded_cut']==int(4.9375*2**30),'caps')
        banks={l:placements(a[l],ranks[l],end) for l in sorted(scope)}
        require(all(len(ids)==48 and 0<=min(ids)<=max(ids)<end for bank in banks.values() for ids in bank.values()),'bank size')
        visits=visit_data(data,len(first));stats={};out[name]=dict(ledger=ledger,policies=stats)
        for rule in ('tail','cover','singleton'):
            ids={l:banks[l][rule] for l in scope}
            result=score(visits,ranks,ids,scope,end);stats[rule]=result
            c=result['counts'];c['tail_common']=sum(len(ids[l]&banks[l]['tail']) for l in scope)
            old=ref[name]['16']['48']
            require(c['file']==old['none']['held']['file'] and c['file_active']==old['none']['held']['file_active'],'T175 denominator')
            if rule=='tail':
                require(c['unlimited']==old['tail']['held']['tt'] and c['dispatch']==old['tail']['held']['tt_active'] and
                        c['unlimited_clear']==c['file_active']-old['tail']['held']['file_active'],'T175 tail')
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
