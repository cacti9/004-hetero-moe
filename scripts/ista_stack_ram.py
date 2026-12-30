"""T296: grouped-stamp stack distances and training-only exact capacity DP."""
import os
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[var]='1'
import json
from pathlib import Path
from collections import Counter
import numpy as np
from ista_variable_ram import read, visit_data, train_ranks, metadata, HOST, MAX_TT, MIN_RAM, span, require
from ista_exclusive import padded

UNIT=2**21
ROOT=Path(__file__).resolve().parents[1]

def distances(layer, rank):
    # Full non-main order, newest first; same stamp is ordered largest ID first.
    order=sorted((e for e in rank if rank[e]<MAX_TT), key=rank.get, reverse=True)
    require(len(order)==MAX_TT and len(set(rank.values()))==384, 'rank coverage')
    result=[]
    for groups,_ in layer:
        ids=[e for e,_,_ in groups if rank[e]<MAX_TT]
        require(len(ids)==len(set(ids)), 'duplicate group')
        positions={e:i for i,e in enumerate(order)}
        result.append([positions[e] for e in ids])
        touched=set(ids)
        order=sorted(ids,reverse=True)+[e for e in order if e not in touched]
    return result

def direct(layer,rank,h,split):
    # Independent bounded cache: actual stamps, evict oldest then smallest ID.
    order=sorted((e for e in rank if rank[e]<MAX_TT),key=rank.get,reverse=True)
    cache={e:rank[e]-MAX_TT for e in order[:h]}
    counts=[Counter(),Counter()]
    for t,(groups,_) in enumerate(layer):
        ids=[e for e,_,_ in groups if rank[e]<MAX_TT]
        misses=[e for e in ids if e not in cache]
        c=counts[int(t>=split)]; c.update(file=len(misses),file_active=bool(misses),visits=1,groups=len(groups),main=len(groups)-len(ids))
        require(len(ids)<=h,'protected set exceeds capacity')
        protected=set(ids)
        for e in ids: cache[e]=t
        while len(cache)>h:
            victim=min((e for e in cache if e not in protected),key=lambda e:(cache[e],e))
            del cache[victim]
    return counts

def curve(ds,lo,hi):
    hist=np.zeros(MAX_TT+1,dtype=np.int64)
    active=np.zeros(MAX_TT+1,dtype=np.int64)
    for d in ds:
        for x in d: hist[x]+=1
        if d: active[max(d)]+=1
    return np.cumsum(hist[::-1])[::-1][lo:hi+1],np.cumsum(active[::-1])[::-1][lo:hi+1]

def optimize(curves,blobs,host,budget):
    # Multiple-choice exact knapsack, excess padded 2MiB units over minimum.
    base=sum(padded((MIN_RAM+1)*b) for b in blobs)
    require((budget-base)%UNIT==0 and base<=budget,'budget units')
    cap=(budget-base)//UNIT
    dp=np.full(cap+1,-1,dtype=np.int64); dp[0]=0
    backs=[]
    for l,b in enumerate(blobs):
        nxt=np.full_like(dp,-1); back=np.full(cap+1,-1,dtype=np.int16)
        for h in range(MIN_RAM,host+1):
            delta=padded((h+1)*b)-padded((MIN_RAM+1)*b)
            require(delta%UNIT==0,'padding units')
            cost=delta//UNIT
            if cost>cap: continue
            gain=int((curves[l][0][0]-curves[l][0][h-MIN_RAM])*b)
            candidate=dp[:cap+1-cost]+gain
            valid=dp[:cap+1-cost]>=0
            target=nxt[cost:]; mask=valid & (candidate>target)
            target[mask]=candidate[mask]; back[cost:][mask]=h
        dp=nxt; backs.append(back)
    at=int(np.argmax(dp)); optimum=int(dp[at]); caps=[0]*40
    for l in reversed(range(40)):
        h=int(backs[l][at]); require(h>=MIN_RAM,'backtrack'); caps[l]=h
        at-=(padded((h+1)*blobs[l])-padded((MIN_RAM+1)*blobs[l]))//UNIT
    require(at==0 and sum(int((curves[l][0][0]-curves[l][0][caps[l]-MIN_RAM])*blobs[l]) for l in range(40))==optimum,'optimal reconstruction')
    return caps,optimum

def main():
    # A tied visit whose next eviction differs from sequential LRU, and a
    # pre-touch classification counterexample (the last group was resident).
    r={i:i for i in range(384)}
    toy=[([(0,1,''),(1,1,'')],0), ([(2,1,''),(352,1,'')],0), ([(0,1,'')],0)]
    d=distances(toy,r)
    for h in (150,151,352):
        c=direct(toy,r,h,1)
        for segment,ds in zip(c,(d[:1],d[1:])):
            require(segment['file']==sum(x>=h for row in ds for x in row) and segment['file_active']==sum(any(x>=h for x in row) for row in ds),'toy equivalence')
    # Small standalone tie and classification checks using full 353 stack.
    toy2=[([(0,1,''),(1,1,'')],0), ([(2,1,''),(352,1,'')],0)]
    dt=distances(toy2,r); require(dt[1][1]==2 and dt[1][0]>=150,'pre-touch classification')
    tie=[([(0,1,''),(1,1,'')],0), ([(0,1,''),(1,1,'')],0)]
    require(distances(tie,r)[1]==[1,0],'tie eviction order')
    layout,scopes=metadata(); blobs=[x[-1] for x in layout]
    old=json.loads((ROOT/'.scratch/T290/aggregate.json').read_text()); out={}
    for name,host in HOST.items():
        first,full=read(name,layout); train=visit_data(first); held=visit_data(full,len(first)); ranks=train_ranks(first)
        curves=[]; all_d=[]
        for l in range(40):
            ds=distances(train[l]+held[l],ranks[l]); n=len(train[l]); all_d.append(ds)
            curves.append((curve(ds[:n],MIN_RAM,host),curve(ds[n:],MIN_RAM,host)))
        budget=old[name]['budget_padded_bytes']; caps,opt=optimize([x[0] for x in curves],blobs,host,budget)
        plans={p:old[name]['plans'][p]['caps'] for p in ('uniform','selective','variable','original')}; plans['stack_optimal']=caps
        rows={}
        for label,plan in plans.items():
            phases=[Counter(),Counter()]
            for l,h in enumerate(plan):
                ds=all_d[l]; n=len(train[l]); ref=direct(train[l]+held[l],ranks[l],h,n)
                for j in range(2):
                    file=int(curves[l][j][0][h-MIN_RAM]); active=int(curves[l][j][1][h-MIN_RAM])
                    require(ref[j]['file']==file and ref[j]['file_active']==active,'direct stack mismatch')
                    require(ref[j]['groups']>=ref[j]['main']+file and ref[j]['visits']==len(train[l] if j==0 else held[l]),'coverage')
                    phases[j].update(ref[j]); phases[j]['file_payload_bytes']+=file*blobs[l]
            used=span(plan,blobs)
            rows[label]={'caps':plan,'padded_bytes':used,'budget_slack_bytes':budget-used,'feasible':used<=budget,'train':dict(phases[0]),'held':dict(phases[1])}
        require(rows['stack_optimal']['feasible'],'feasible')
        require(rows['stack_optimal']['train']['file_payload_bytes']<=min(rows[p]['train']['file_payload_bytes'] for p in ('uniform','selective','variable')),'DP dominance')
        out[name]={'host_original':host,'budget_padded_bytes':budget,'min_ram':MIN_RAM,'training_savings_vs_min_bytes':opt,'plans':rows}
        print(name,flush=True)
    path=ROOT/'.scratch/T296/aggregate.json'; path.write_text(json.dumps(out,indent=2)+'\n')

if __name__=='__main__': main()
