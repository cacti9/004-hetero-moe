"""T290: static, training-only variable host caps; aggregate-only CPU replay."""
import json
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_one_job import read, visit_data, train_ranks, metadata, HOST, MAX_TT, require, score as one_job_score
from ista_exclusive import padded

MIN_RAM = 150
CUT = 48

def span(caps, blobs):
    return sum(padded((h+1)*b) for h,b in zip(caps,blobs))

def losses(visits,ranks,blobs):
    out=[]
    for l,layer in enumerate(visits):
        freq=Counter(e for groups,_ in layer for e,_,_ in groups)
        byrank=[0]*384
        for e,n in freq.items(): byrank[ranks[l][e]]=n*blobs[l]
        prefix=[0]
        for n in byrank: prefix.append(prefix[-1]+n)
        out.append(prefix)
    return out

def choose(visits,ranks,blobs,host,budget):
    # Greedy marginal payload saved per additional padded byte, stepping to the
    # last cap within each padding plateau. Not a global knapsack optimum.
    loss=losses(visits,ranks,blobs); caps=[MIN_RAM]*40
    require(span(caps,blobs)<=budget,'minimum infeasible')
    while True:
        used=span(caps,blobs); candidates=[]
        for l,h in enumerate(caps):
            if h==host: continue
            old=padded((h+1)*blobs[l]); n=h+1
            while n<host and padded((n+2)*blobs[l])==padded((n+1)*blobs[l]): n+=1
            cost=padded((n+1)*blobs[l])-old
            if used+cost>budget: continue
            gain=loss[l][MAX_TT-h]-loss[l][MAX_TT-n]
            candidates.append((float('inf') if not cost else gain/cost,gain,-cost,-l,n))
        if not candidates: break
        _,_,_,neg,n=max(candidates); caps[-neg]=n
    return caps

def score(visits,ranks,caps,blobs,scope,bank=False,host=None):
    c=Counter()
    for l,layer in enumerate(visits):
        end=MAX_TT-caps[l]
        for groups,_ in layer:
            file=[]
            for e,_,_ in groups:
                r=ranks[l][e]; c['groups']+=1
                if r>=MAX_TT: c['main']+=1
                elif r>=end: c['ram']+=1
                else: file.append(r)
            admit=bool(bank and l in scope and any(MAX_TT-host<=r<MAX_TT-host+CUT for r in file))
            left=len(file)-admit
            c.update(visits=1,file=left,file_payload_bytes=left*blobs[l],file_active=left>0,card_jobs=admit)
    require(c['groups']==c['main']+c['ram']+c['file']+c['card_jobs'],'conservation')
    return dict(c)

def main():
    layout,scopes=metadata(); blobs=[r[-1] for r in layout]; scope=scopes['iq']
    require(len(scope)==16 and len(blobs)==40,'layout')
    runs={}; out={}
    ref=json.loads((Path(__file__).resolve().parents[1]/'.scratch/T285/aggregate.json').read_bytes())
    for name,host in HOST.items():
        first,full=read(name,layout); train=visit_data(first); held=visit_data(full,len(first)); ranks=train_ranks(first)
        original=[host]*40; selective=[host-(CUT if l in scope else 0) for l in range(40)]
        budget=span(selective,blobs); require(span(original,blobs)-budget==int(4.9375*2**30),'T175 padded cut')
        uniform=max(h for h in range(MIN_RAM,host+1) if span([h]*40,blobs)<=budget)
        caps=choose(train,ranks,blobs,host,budget)
        end=MAX_TT-host+CUT
        banks={l:set(range(end-CUT,end)) for l in scope}
        check=one_job_score(held,ranks,banks,scope,end)['counts']
        old=ref[name]['policies']['tail']['counts']
        for key in ('file','file_active','dispatch','remain'):
            require(check[key]==old[key], 'T285 reconciliation '+key)
        runs[name]=(host,train,held,ranks,caps,budget,original,selective,uniform)
    for name,(host,train,held,ranks,caps,budget,original,selective,uniform) in runs.items():
        other=next(k for k in runs if k!=name); oh,_,_,_,ocaps,*_=runs[other]
        # Transfer absolute learned capacities; clamp to destination's stock maximum.
        transfer=[min(host,x) for x in ocaps]
        raw_transfer_span=span(transfer,blobs)
        # Budget repair independent of target routing: remove from the largest
        # transferred cap, fixed layer-index tie break, until feasible.
        while span(transfer,blobs)>budget:
            l=max((i for i in range(40) if transfer[i]>MIN_RAM), key=lambda i:(transfer[i],-i))
            transfer[l]-=1
        plans={'original':original,'uniform': [uniform]*40,'selective':selective,'variable':caps,'transfer':transfer}
        rows={}
        for label,p in plans.items():
            used=span(p,blobs); require(min(p)>=MIN_RAM and max(p)<=host,'cap bounds')
            rows[label]={'caps':p,'padded_bytes':used,'budget_slack_bytes':budget-used,'feasible':used<=budget,
                         'train':score(train,ranks,p,blobs,scope), 'held':score(held,ranks,p,blobs,scope)}
        rows['one_card']={'caps':selective,'padded_bytes':budget,'budget_slack_bytes':0,'feasible':True,
                          'train':score(train,ranks,selective,blobs,scope,True,host),
                          'held':score(held,ranks,selective,blobs,scope,True,host)}
        require(rows['transfer']['feasible'] and rows['variable']['feasible'], 'budget')
        ref_counts=ref[name]['policies']['tail']['counts']
        require(rows['one_card']['held']['card_jobs']==ref_counts['dispatch'] and
                rows['selective']['held']['file']-rows['one_card']['held']['file']==ref_counts['dispatch'] and
                rows['selective']['held']['file_active']-rows['one_card']['held']['file_active']==ref_counts['clear'], 'one-card accounting')
        out[name]={'host_original':host,'budget_padded_bytes':budget,'min_ram':MIN_RAM,'max_ram':host,'plans':rows,'transfer_source':other,'transfer_raw_padded_bytes':raw_transfer_span,'transfer_repair_homes':sum(min(host,x)-y for x,y in zip(ocaps,transfer))}
    print(json.dumps(out,indent=2))
if __name__=='__main__': main()
