"""T144 — aggregate-only file-first fixed BFP4_B placement under two card budgets."""
import json
import os
from pathlib import Path
import random
import sys

for var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[var] = '1'
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ista_exclusive import BUDGET, EXPERT, HOST, MAX_TT, ROOT, metadata, padded, require, shadow, v2

SIZE = EXPERT['444']
CAP = BUDGET // SIZE
CARD = np.arange(40) >= 19
COST = {'T091': [271583,274003,277153,288373], 'hyp': [330000]*4,
        'T105': [390623,392784,397563,407903]}


def read(run, layout):
    base = ROOT/'.scratch'/run/'on'
    paths = [base/f'{p}.jsonl' for p in ('first','second')]
    extra = None
    if run == 'T099':
        data,extra = shadow.load(base/'trace/ista-shadow.bin')
        require(shadow.summarize(data,extra,paths)['timings_matched'], 'shadow counters')
    else:
        data = v2.load(base/'trace/ista-v2.bin')
        summary = v2.summarize(data)
        v2.reconcile(summary, paths)
        require(summary['server_counters_matched'], 'v2 counters')
    cuts = []
    for i,r in enumerate(v2.records(data)):
        if extra is not None:
            fields = shadow.EXTRA.unpack_from(extra,i*shadow.EXTRA.size)
            require(fields[11] == layout[r['layer']][-1], 'layer bytes')
        require(all(t in ('main','ram','refill_pending','refill_ready') for _,_,t in r['groups']), 'tier')
        if r['terminal']:
            cuts.append((i+1)*v2.SIZE)
    require(len(cuts)==2 and cuts[-1]==len(data), 'request split')
    return data[:cuts[0]], data


def visit_data(data, skip=0):
    visits = [[] for _ in range(40)]
    for i,r in enumerate(v2.records(data)):
        if i*v2.SIZE >= skip:
            t = r['ns']
            visits[r['layer']].append((r['groups'],t['file_done']-t['lookup_end']))
    return visits


def training(visits, blobs, host, split=False):
    ks = np.r_[0, MAX_TT-host:MAX_TT+1]
    relief = np.array([[0]+[padded((host+1)*b)-padded((MAX_TT+1-k)*b) for k in ks[1:]] for b in blobs])
    groups = np.zeros_like(relief)
    excess = np.zeros_like(relief)
    rng = random.Random(75)
    ranks = []
    for l,layer in enumerate(visits):
        freq = [0]*384
        sample = layer[:len(layer)//2] if split else layer
        for items,_ in sample:
            for e,_,_ in items:
                freq[e] += 1
        ids = list(range(384))
        rng.shuffle(ids)
        ids.sort(key=freq.__getitem__)
        rank = {e:i for i,e in enumerate(ids)}
        ranks.append(rank)
        if split:
            layer = layer[len(layer)//2:]
        # Each visit contributes once at every k above each member's rank.
        delta = np.zeros((len(layer),385), dtype=np.int16)
        for i,(items,_) in enumerate(layer):
            for e,_,_ in items:
                delta[i,rank[e]+1] = 1
        counts = delta.cumsum(axis=1)[:,ks]
        done = np.array([ns for _,ns in layer])
        groups[l] = counts.sum(axis=0)
        excess[l] = np.maximum(0,counts*330000-done[:,None]).sum(axis=0)
    return ranks,ks,relief,groups,excess


def choose(ks, utility):
    # Multiple-choice capacity DP: best score using at most j slots so far.
    picks = np.zeros(40,dtype=int)
    j = np.arange(CAP+1)[:,None]-ks
    j[j<0] = -1
    for card in (False, True):
        layers = np.flatnonzero(CARD==card)
        best = np.r_[np.zeros(CAP+1), -np.inf]
        back = {}
        for l in layers:
            candidates = best[j] + utility[l]
            back[l] = candidates.argmax(axis=1)
            best[:-1] = candidates[np.arange(CAP+1),back[l]]
        free = CAP
        for l in reversed(layers):
            picks[l] = back[l][free]
            free -= ks[picks[l]]
        require(free>=0 and np.isclose(best[CAP],utility[layers,picks[layers]].sum()), 'DP reconstruction')
    return picks


def optimize(train,blobs,host,iq):
    ranks,ks,relief,groups,excess = training(train,blobs,host)
    rows = np.arange(40)
    def sumat(field,p):
        return int(field[rows,p].sum())
    ref = np.array([int(np.searchsorted(ks,200)) if l in iq else 0 for l in rows])
    R,G,E = [sumat(m,ref) for m in (relief,groups,excess)]
    plans = {'control':ref}
    # Supported training points only. Compare to homogeneous byte objective as ablation.
    for label,reward in [('actual',relief/R),('flat',np.broadcast_to(relief[0]/R,relief.shape)),('split',relief/R),('cap200',relief/R)]:
        if label=='cap200':
            reward = np.where(ks<=200,reward,-np.inf)
        g,x = groups,excess
        if label=='split':
            _,_,_,g,x = training(train,blobs,host,True)
        G,E = sumat(g,ref),sumat(x,ref)
        for pct in ([50,100] if label=='split' else [100]):
            eligible = []
            lo,hi = 0.,8.
            for _ in range(12):
                penalty = (lo+hi)/2
                p = choose(ks,reward-penalty*(g/G+x/E)/2)
                if 100*sumat(g,p)<=pct*G and 100*sumat(x,p)<=pct*E and sumat(groups,p)<=sumat(groups,ref) and sumat(excess,p)<=sumat(excess,ref):
                    eligible.append(p)
                    hi = penalty
                else:
                    lo = penalty
            require(eligible, 'no feasible candidate')
            plans[label+'_'+str(pct)] = max(eligible,key=lambda p: reward[rows,p].sum())
    return ranks,{name:(ks[p],dict(relief=sumat(relief,p),groups=sumat(groups,p),
                   excess_ns=sumat(excess,p))) for name,p in plans.items()}


def evaluate(visits,ranks,k):
    service = {name:dict(fit=0,excess_ns=0,demand_ns=0) for name in COST}
    active = groups = main = ram = over2 = 0
    for l,layer in enumerate(visits):
        if not k[l]:
            continue
        for items,deadline in layer:
            bins = []
            for e,n,t in items:
                if ranks[l][e] < k[l]:
                    bins.append((n-1).bit_length())
                    main += t=='main'
                    ram += t=='ram'
            if not bins:
                continue
            active += 1
            groups += len(bins)
            over2 += len(bins)>2
            for name,cost in COST.items():
                demand = sum(cost[b] for b in bins)
                service[name]['fit'] += demand<=deadline
                service[name]['demand_ns'] += demand
                service[name]['excess_ns'] += max(0,demand-deadline)
    return dict(active=active,groups=groups,stock_main=main,stock_ram=ram,over2=over2,service=service)


def main():
    layout,scopes = metadata()
    blobs = [row[-1] for row in layout]
    require(CAP==1617 and sum(blobs)==299151360,'geometry')
    output = dict(size=SIZE,budget=BUDGET,capacity=CAP)
    for run,host in HOST.items():
        first,full = read(run,layout)
        train = visit_data(first)
        ranks,plans = optimize(train,blobs,host,scopes['iq'])
        test = visit_data(full,len(first))
        old = sum(padded((host+1)*b) for b in blobs)
        out = output[run] = dict(reconciled=True,train_windows=len(train[0]),test_windows=len(test[0]),old=old,plans={})
        for name,(k,stats) in plans.items():
            slots = [int(k[CARD==c].sum()) for c in (False,True)]
            require(max(slots)<=CAP and all(ki==0 or MAX_TT-host<=ki<=MAX_TT for ki in k),'homes')
            check = evaluate(train,ranks,k)
            require(check['groups']==stats['groups'] and check['service']['hyp']['excess_ns']==stats['excess_ns'],'training audit')
            homes = [MAX_TT-int(ki) if ki else host for ki in k]
            new = sum(padded((h+1)*b) for h,b in zip(homes,blobs))
            require(old-new==stats['relief'],'relief')
            by_size = {b:sorted(int(ki) for ki,s in zip(k,blobs) if s==b and ki) for b in sorted(set(blobs))}
            out['plans'][name] = dict(train=stats,test=evaluate(test,ranks,k),slots=slots,k_by_blob_bytes=by_size,
                selected=int(np.count_nonzero(k)),raw_delta=sum((host-h)*b for b,h in zip(blobs,homes)),new=new)
            if name=='control':
                require(slots==[1600,1600] and old-new==(7616856064 if host==222 else 7751073792),'T141 control')
    print(json.dumps(output,indent=2))


if __name__=='__main__':
    main()
