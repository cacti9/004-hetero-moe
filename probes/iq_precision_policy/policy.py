"""T123: no outside training data, no output except aggregate metrics."""
from collections import Counter
import itertools
import json
import os
from pathlib import Path
import stat
import sys
from types import MappingProxyType
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'probes/ista_precision'))
import screen as p
from screen import prev,a,require

CUT = 6
CASES = tuple(''.join(v) for v in itertools.product('48',repeat=3))
COST = np.array([v.count('8') for v in CASES])
KEYS = tuple((l,e) for l in a.capture.LAYERS for e in range(384))
CARD = np.array([l>=20 for l,e in KEYS],dtype=int)
BASE_BYTES, STEP, LIMIT = 19906560,5898240,32207408128
# One padded page of descriptors per card: 16 B per (layer, expert), 256 B alignment.
META = 16*1152
SEEDS = 64


def keys(rows):
    return [(r.layer,e) for r in rows for e in r.ids]


def split(rows):
    train = tuple(r for r in rows if r.window<=CUT)
    test = tuple(r for r in rows if r.window>CUT)
    require(len(train)==len(test)==36 and train[-1].window<test[0].window)
    return train,test


def coverage(tr,te):
    def events(rows,cpu):
        return [(r.layer,e) for r in rows for j,e in enumerate(r.ids) if not cpu or not (r.gpu_mask>>j&1)]
    def group(train_cpu,test_cpu):
        cnt = Counter(events(tr,train_cpu))
        seen = Counter(events(te,test_cpu))
        def stats(n):
            return dict(eligible=sum(m>=n for m in cnt.values()),
                        distinct_test=sum(cnt[k]>=n for k in seen),
                        test_slots=sum(m for k,m in seen.items() if cnt[k]>=n),
                        anchors=sum(any(cnt[k]>=n for k in events([r],test_cpu)) for r in te))
        return dict(train_slots=sum(cnt.values()),test_slots=sum(seen.values()),
                    distinct_train=len(cnt),distinct_test=len(seen),
                    support={str(n):stats(n) for n in (1,2,3,4)})
    return dict(all=group(False,False),cpu=group(True,True),pooled_to_cpu=group(False,True))


def evaluate(rows,fd,base,cache,cal):
    # Never cache outputs between splits. Cache all training IQ bytes in RAM, irrespective
    # of future reuse, so no layer/expert is read twice or selected by future access.
    jobs = {}
    for i,r in enumerate(rows):
        for j,e in enumerate(r.ids): jobs.setdefault((r.layer,e),[]).append((i,j))
    out = np.full((8,len(rows),6,a.N),np.nan,dtype='f')
    size = a.SLICE//3
    reads = 0
    for key,items in sorted(jobs.items()):
        if key in cache:
            raw = cache[key]
        else:
            raw = a.read_slice(fd,base,*key)
            reads+=1
            if cal: cache[key]=raw
        ix,jx = zip(*items)
        x = np.array([rows[i].x for i in ix],dtype='f')
        mats=[]
        for k in range(3):
            n,w = (2304,a.N) if k<2 else (a.N,2304)
            mats.append(p.convert(raw[k*size:(k+1)*size],n,w)[:2])
        out[:,ix,jx,:] = p.forward(*mats,x)
        del mats
    require(np.isfinite(out).all())
    return out,reads


def reference(rows):
    y = np.array([r.y for r in rows],dtype='f')
    wt = np.array([r.weights for r in rows],dtype='f')
    s = prev.routed(y,wt)
    require((np.linalg.norm(s,axis=1)>0).all())
    return y,wt,s


def loss_table(rows,out):
    y,w,s = reference(rows)
    den = np.square(s.astype('d')).sum(1)
    # Calibration-only additive surrogate: normalized squared contribution to
    # routed error for each slot, no cross-terms across different experts.
    data = np.stack([np.square(t.astype('d')-y).sum(2)*np.square(w.astype('d'))/den[:,None]
                     for t in out],axis=-1)
    costs = {}
    for key,t in zip(keys(rows),data.reshape(-1,8)):
        costs.setdefault(key,np.zeros(8))[:] += t
    return costs


def dp(loss,budget):
    # Exact minimum of additive loss at exact (not upper-bound) upgrade quota.
    scores = np.full(budget+1,np.inf)
    scores[0]=0
    back = []
    for row in loss:
        candidate = np.full((8,budget+1),np.inf)
        for i,c in enumerate(COST):
            if c<=budget: candidate[i,c:] = scores[:budget+1-c]+row[i]
        back.append(candidate.argmin(0))
        scores = candidate.min(0)
    require(np.isfinite(scores[budget]))
    res = []
    for choice in reversed(back):
        j = choice[budget]
        res.append(j)
        budget -= COST[j]
    require(budget==0)
    return res[::-1]


def fit(rows,out):
    require(all(r.window<=CUT for r in rows))
    cnt = Counter(keys(rows))
    table = loss_table(rows,out)
    eligible = tuple(k for k in KEYS if cnt[k]>=2)
    def best(loss,b):
        ix = np.flatnonzero(COST==b)
        return ix[np.argmin(loss[ix])]
    # Common fallback: choose one uniform layout using training observations only.
    fallback = best(sum(table.values()),1)
    frozen = {}
    billing = {}
    for b in (1,2):
        uniform = fallback if b==1 else best(sum(table[k] for k in eligible),b)
        plans = {name:dict.fromkeys(KEYS,fallback) for name in ['uniform','projection','adaptive']+
                 [f'freq{i}' for i in range(SEEDS)]}
        for k in eligible:
            plans['uniform'][k] = uniform
            plans['projection'][k] = best(table[k],b)
        charges = []
        for card in (0,1):
            group = [k for k in eligible if int(k[0]>=20)==card]
            quota = b*len(group)
            plans['adaptive'].update(zip(group,dp([table[k] for k in group],quota)))
            # Only count ranks. Whole experts upgraded first; if the last
            # expert is partial its projection order is fixed by the seed too.
            for t in range(SEEDS):
                rng = np.random.default_rng(123+2*t+card)
                order = sorted(range(len(group)),key=lambda i:(-cnt[group[i]],rng.random()))
                for pos,index in enumerate(order):
                    n = min(3,max(0,quota-3*pos))
                    case = ''.join(rng.permutation(list('8'*n+'4'*(3-n))))
                    plans[f'freq{t}'][group[index]] = CASES.index(case)
            charge = 1152*BASE_BYTES + STEP*(1152-len(group)+quota) + META
            require(charge<=LIMIT)
            charges.append(charge)
        for plan in plans.values():
            require(all(plan[k]==fallback for k in KEYS if cnt[k]<2))
            for card in (0,1):
                cost = sum(BASE_BYTES+STEP*int(COST[plan[k]]) for k,c in zip(KEYS,CARD) if c==card)
                require(cost+META==charges[card])
        billing[b]=dict(bytes_per_card=charges,uniform=CASES[uniform],fallback=CASES[fallback],
                        eligible=len(eligible),adaptive_mix=dict(Counter(CASES[plans['adaptive'][k]] for k in eligible)))
        frozen[b]=MappingProxyType({k:MappingProxyType(v) for k,v in plans.items()})
    return MappingProxyType(frozen),billing,cnt


def stats(v):
    return dict(n=len(v),mean=float(v.mean()),median=float(np.median(v)),p95=float(np.percentile(v,95)),
                maximum=float(v.max()))


def paired(trial,control):
    delta = trial-control
    return dict(**stats(delta),wins=int((delta<0).sum()),ties=int((delta==0).sum()),
                losses=int((delta>0).sum()),windows_lower_mean=int((delta.reshape(-1,6).mean(1)<0).sum()))


def score(rows,out,plans,cnt):
    require(all(r.window>CUT for r in rows))
    y,wt,ref = reference(rows)
    rows_keys = keys(rows)
    eligible = np.array([cnt[k]>=2 for k in rows_keys]).reshape(len(rows),6)
    cpu = np.array([[not (r.gpu_mask>>j&1) for j in range(6)] for r in rows])
    den = np.linalg.norm(ref.astype('d'),axis=1)
    def eval_one(budget,mask):
        def err(plan):
            v = np.array([plan[k] for k in rows_keys]).reshape(len(rows),6)
            selected = out[v,np.arange(len(rows))[:,None],np.arange(6)]
            r = prev.routed(np.where(mask[:,:,None],selected,y),wt)
            return 100*np.linalg.norm(r.astype('d')-ref,axis=1)/den
        scores = {name:err(plan) for name,plan in budget.items()}
        base = scores['uniform']
        controls = np.stack([scores[f'freq{i}'] for i in range(SEEDS)])
        changed = eligible & mask
        info = dict(affected_anchors=int(changed.any(1).sum()),affected_slots=int(changed.sum()),
                    freq_mean_distribution=stats(controls.mean(1)),freq_p95_distribution=stats(np.percentile(controls,95,axis=1)))
        for name in ('uniform','freq0','projection','adaptive'):
            v = scores[name]
            report = dict(all=stats(v),eligible_anchors=stats(v[changed.any(1)]))
            if name!='uniform': report['vs_uniform']=paired(v,base)
            if name in ('projection','adaptive'):
                report.update(vs_frequency=paired(v,controls[0]),
                              lower_mean_than_freq_seeds=int((v.mean()<controls.mean(1)).sum()),
                              changed_vs_uniform=int(sum(budget[name][k]!=budget['uniform'][k] and bool(m)
                                                     for k,m in zip(rows_keys,mask.ravel()))))
            info[name]=report
        return info
    return {b:dict(all=eval_one(ps,np.ones_like(cpu)),cpu=eval_one(ps,cpu)) for b,ps in plans.items()}


def real(rows):
    tr,te=split(rows)
    fd=os.open(a.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_size==a.SIZE)
        base=a.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
        cache={}
        first,n=evaluate(tr,fd,base,cache,True)
        plans,billing,cnt=fit(tr,first)
        del first
        # No scores, reranking, or fitting on held-out data before this boundary.
        second,m=evaluate(te,fd,base,cache,False)
        require(n+m==len(set(keys(rows))) and st.st_mtime_ns==os.fstat(fd).st_mtime_ns)
        cache.clear()
    finally:
        os.close(fd)
    return dict(coverage=coverage(tr,te),billing=billing,reads=n+m,results=score(te,second,plans,cnt))


def test():
    rng=np.random.default_rng(123)
    table=rng.random((4,8))
    for b in range(13):
        sol=dp(table,b)
        exact=min(sum(table[i,v] for i,v in enumerate(seq)) for seq in itertools.product(range(8),repeat=4)
                  if sum(COST[list(seq)])==b)
        require(sum(table[i,v] for i,v in enumerate(sol))==exact)
    z=tuple(rng.standard_normal(shape,dtype='f') for shape in [(2,64,96),(2,64,96),(2,96,64)])
    x=rng.standard_normal((3,96),dtype='f')
    values=p.forward(*z,x)
    for i,case in enumerate(CASES):
        mats={role:m['48'.index(ch)] for role,m,ch in zip(p.q.ROLES,z,case)}
        require(np.array_equal(values[i],p.q.expert(mats,x,10.,True)[3]))
    anchors=[a.capture.Anchor(i//6+1,l,1,21,tuple(range(6)),(.25,)*6,np.ones(a.N,'f'),
                              np.ones((6,a.N),'f')) for i,l in enumerate(a.capture.LAYERS*2)]
    synthetic=np.broadcast_to(np.arange(8,dtype='f')[:,None,None,None],(8,12,6,a.N))
    plans,charges,cnt=fit(anchors,synthetic)
    test_rows=[r._replace(window=r.window+6) for r in anchors]
    metrics=score(test_rows,synthetic,plans,cnt)
    require(metrics[1]['all']['adaptive']['all']['mean']<=metrics[1]['all']['uniform']['all']['mean'])
    json.dumps((metrics,charges),allow_nan=False)


if __name__=='__main__':
    test()
    if sys.argv[1:]==['test']:
        print('PASS: all exact budgets against brute force; eight projection layouts vs T054')
    else:
        try:
            rows=a.capture.load(prev.CAPTURE)
            np.seterr(invalid='raise',divide='raise',over='raise')
            if sys.argv[1:]==['coverage']: result=coverage(*split(rows))
            elif sys.argv[1:]==['real']: result=real(rows)
            else: raise ValueError
            print(json.dumps(result,indent=2,allow_nan=False))
        except Exception:
            raise SystemExit('Rejected: private inputs or policy validation failed') from None
