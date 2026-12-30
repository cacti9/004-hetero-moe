"""T295. Paired request-two grouped-eviction surrogate with optional one-credit bypass."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from ista_variable_ram import read,visit_data,metadata,train_ranks,span,require,MAX_TT,HOST


def step(state,visit,ranks,clock,bank=()):
    # The initial state uses negative rank stamps, subsequent stamps tie across a group.
    hits=[];missing=[]
    for e,n in visit:
        (hits if e in state else missing).append(e)
    picked=None
    if missing:
        picked=max((e for e in missing if e in bank),key=ranks.__getitem__,default=None)
    for e in hits:state[e]=clock
    for e in missing:
        if e==picked:continue
        victim=min(state,key=lambda k:(state[k],k))
        require(state[victim]<clock,'no victim outside protected visit')
        del state[victim];state[e]=clock
    return missing,picked


def prepare(visits,ranks):
    return [[tuple((e,n) for e,n,_ in groups if ranks[l][e]<MAX_TT) for groups,_ in layer]
            for l,layer in enumerate(visits)]


def warm(train,ranks,caps):
    states=[];miss=[]
    for layer,rank,h in zip(train,ranks,caps,strict=True):
        state={e:r-MAX_TT for e,r in rank.items() if MAX_TT-h<=r<MAX_TT};counts=Counter()
        for i,visit in enumerate(layer,1):
            missing,pick=step(state,visit,rank,i);counts.update(missing)
        require(len(state)==h,'warm size');states.append(state);miss.append(counts)
    return states,miss


def plans(iq,ranks,miss,caps):
    qualified={l:[e for e in ranks[l] if ranks[l][e]<MAX_TT] for l in iq}
    def key(l,e):return (miss[l][e],ranks[l][e],-l)
    order=sorted(((l,e) for l in iq for e in qualified[l]),key=lambda x:key(*x),reverse=True)
    return {'none':{},'static':{l:{e for e,r in ranks[l].items() if MAX_TT-caps[l]-48<=r<MAX_TT-caps[l]} for l in iq},
            'local':{l:set(sorted(qualified[l],key=lambda e:key(l,e),reverse=True)[:48]) for l in iq},
            'global':{l:{e for j,e in order[:768] if j==l} for l in iq}}


def evaluate(held,ranks,blobs,warm_states,banks,offsets):
    require(sum(map(len,banks.values())) in (0,768),'bank size')
    c=Counter(issued=0,multi=0,near=0,clear=0,excess=0,nt1_ge4=0)
    for l,(layer,initial,rank,size) in enumerate(zip(held,warm_states,ranks,blobs,strict=True)):
        state=dict(initial);bank=banks.get(l,set());offset=offsets[l]
        for i,visit in enumerate(layer,1):
            miss,pick=step(state,visit,rank,offset+i,bank)
            n=len(miss);jobs=int(pick is not None);files=n-jobs
            c['cpu_candidates']+=len(visit);c['visits']+=1;c['ram']+=len(visit)-n
            c['file']+=files;c['bytes']+=files*size;c['active']+=files>0
            if jobs:
                c['issued']+=1;c['clear']+=files==0;c['multi']+=dict(visit)[pick]>1
                c['excess']+=sum(e in bank for e in miss)-1
                singles=sum(w==1 and e not in miss for e,w in visit)
                c['nt1_ge4']+=singles>=4;c['near']+=len(visit)-n<4
        require(len(state)==len(initial),'ending size')
    require(c['cpu_candidates']==c['ram']+c['file']+c['issued'],'group accounting')
    return c


def test():
    state={0:-3,1:-2,2:-1};rank={i:i for i in range(8)}
    require(step(state,[(0,1),(3,1)],rank,1)==([3],None) and state=={0:1,2:-1,3:1},'protect later hit')
    require(step(state,[(4,1),(5,2)],rank,2,{4,5})==([4,5],5) and state=={0:1,3:1,4:2},'bypass')
    step(state,[(5,1)],rank,3);require(state=={3:1,4:2,5:3},'ties')
    step(state,[(0,1),(3,1)],rank,4);require(state=={3:4,0:4,5:3},'protect before processing')


def main():
    test();raw=(ROOT/'.scratch/T290/aggregate.json').read_bytes()
    require(sha256(raw).hexdigest()=='32e18c7d7b8e08fa48198b72b7cb9cf3b0eefe59fead16ec002ebf57b96f4996','plan pin')
    plans0=json.loads(raw);layout,scope=metadata();iq=scope['iq'];blobs=[b[-1] for b in layout]
    out={}
    for run,h in HOST.items():
        first,data=read(run,layout);ranks=train_ranks(first);train=prepare(visit_data(first),ranks)
        offsets=list(map(len,train));prior=plans0[run];sets={}
        for name in ('original','uniform','selective','variable','transfer'):
            item=prior['plans'][name];caps=item['caps'];used=span(caps,blobs)
            require(used==item['padded_bytes'] and (used<=prior['budget_padded_bytes'])==(name!='original'),'ledger')
            state,miss=warm(train,ranks,caps);banks=plans(iq,ranks,miss,caps)
            if name=='original':banks={'none':{}}
            sets[name]=state,banks
        held=prepare(visit_data(data,len(first)),ranks);summary=out[run]={}
        for name,(states,banks) in sets.items():
            table=summary[name]={}
            for rule,bank in banks.items():
                c=table[rule]=evaluate(held,ranks,blobs,states,bank,offsets)
                require(c['cpu_candidates']==prior['plans'][name]['held']['groups']-prior['plans'][name]['held']['main'],'T290')
                require(c['visits']==prior['plans'][name]['held']['visits'],'visits')
        best={k:min(row['none'][k] for name,row in summary.items() if name!='original') for k in ('bytes','active')}
        for name,table in summary.items():
            for rule,c in table.items():
                if rule!='none':c['pass']=all(100*c[k]<=95*v for k,v in best.items())
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
