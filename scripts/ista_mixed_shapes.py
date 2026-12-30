"""T162 — aggregate main-bucket shape coverage for frozen T151 prefixes."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ista_quality_exposure import events, metadata, rank, read, require

KS = (16,32)
LIMIT = 32


def cp(rows):
    # Only the envelope predicate at exact caps; not a launch-path assertion.
    return len(rows)>=2 and sum(rows)>=8 and (len(rows)>=4 or sum(rows)>=4*len(rows))


def collect(records,keys,layout):
    result = {k:Counter() for k in KS}
    selected = {key:i for i,key in enumerate(keys)}
    for r in records:
        l = r['layer']
        _,a,b,_,_ = layout[l]
        items = [(selected.get((l,e),len(keys)),n,t) for e,n,t in r['groups']]
        for k in KS:
            mx,iq,remote = [],[],[]
            for pos,n,tier in items:
                if pos<k:
                    (mx if tier=='main' else remote).append(n)
                elif tier=='main':
                    iq.append(n)
            if mx or remote:
                shape = (f'{a}/{b}',r['rows'],tuple(sorted(mx,reverse=True)),
                         tuple(sorted(iq,reverse=True)),tuple(sorted(remote,reverse=True)))
                result[k][shape] += 1
    return result


def distance(x,y):
    # Sorted multiplicity vectors padded with zeros: L1 equals the sum of
    # absolute differences of the number of groups reaching each row depth.
    return abs(sum(x)-sum(y)) if not x or not y else (sum(abs(a-b) for a,b in zip(x,y)) +
            sum(x[len(y):])+sum(y[len(x):]))


def near(x,y):
    a,w,m,q,r = x
    b,v,n,p,s = y
    return (a==b and not r and not s and abs(w-v)<=1 and len(m)==len(n) and
            cp(m)==cp(n) and abs(len(q)-len(p))<=2 and bool(q)==bool(p) and
            distance(m,n)<=1 and distance(q,p)<=3)


def suite(train):
    pool = train[16]+train[32]
    # Support cutoff in a single training prefix, never count duplication as evidence.
    candidates = [s for s in sorted(pool) if not s[4] and max(train[k][s] for k in KS)>=5]
    links = {s:{x for x in pool if near(x,s)} for s in candidates}
    picked = []
    for _ in range(LIMIT):
        best = max(links,key=lambda s:(sum(pool[x] for x in links[s]),pool[s]))
        require(links[best],'empty marginal')
        picked.append(best)
        matched = links.pop(best)
        for link in links.values():
            link.difference_update(matched)
    # Structured stress probes, not sample rows: bracket 2x4 MX envelope,
    # one heavy MX and three distinct groups; include long windows.
    for a in ('19/19','19/16'):
        for w,m in [(6,(5,)),(6,(4,3)),(6,(4,4)),(8,(5,4,3))]:
            picked.append((a,w,m,(4,3,3,2,2,2)+(1,)*8,()))
    for _,w,m,q,_ in picked:
        require(max(m+q)<=w and sum(m+q)<=6*w, 'infeasible bucket')
        # Synthetic token assignments: contiguous chunks on a cyclic width-w ring.
        loads = Counter()
        cursor = 0
        for n in m+q:
            token = {(cursor+i)%w for i in range(n)}
            require(len(token)==n,'duplicate synthetic token')
            loads.update(token)
            cursor += n
        require(max(loads.values())<=6,'synthetic route width')
    return picked


def describe(shapes,templates):
    tally = Counter()
    hists = {n:Counter() for n in ('type','width','selected_groups','other_main_groups',
                                   'selected_rows','other_main_rows','remote_rows')}
    weights = [0]*len(templates)
    for x,count in sorted(shapes.items()):
        a,w,m,q,r = x
        n = len(m)+len(r)
        exact = any(m==(j,) and q==(j,)*3 for j in (1,2,4,8)) and not r
        one = len(m)==1 and m[0] in (1,2,4,8) and not r
        loose = any(near(x,(a,w,(j,),(j,)*3,())) for j in (1,2,4,8))
        require(not exact or loose,'near-match nesting')
        for label,key in [('type',a),('width',w),('selected_groups',n),('other_main_groups',len(q))]:
            hists[label][key] += count
        for label,rows in [('selected_rows',m+r),('other_main_rows',q),('remote_rows',r)]:
            for j in rows:
                hists[label][j] += count
        tally.update(visits=count,groups=n*count,assignments=(sum(m)+sum(r))*count,
                     remote_visits=bool(r)*count,remote_groups=len(r)*count,
                     other_groups=len(q)*count,nonuniform_other=(len(set(q))>1)*count,
                     nonuniform_mx=(len(set(m))>1)*count,cp_envelope=cp(m)*count,
                     t154_exact_typeblind=exact*count,t154_exact=(exact and a=='19/19')*count,
                     t154_width=(exact and a=='19/19' and w==m[0])*count,
                     t154_near_typeblind=loose*count,t154_near=(loose and a=='19/19')*count,
                     isolated_m=one*count,isolated_type=(one and a=='19/19')*count,
                     suite_exact=(x in templates)*count,core_exact=(x in templates[:LIMIT])*count)
        for i,t in enumerate(templates):
            if near(x,t):
                weights[i] += count
                tally.update(covered=count,covered_groups=n*count,covered_assignments=(sum(m)+sum(r))*count)
                break
    require(sum(weights)==tally['covered'] and sum(hists['selected_rows'].values())==tally['groups'],'shape partition')
    return dict(totals=tally,hist=hists,weights=weights)


def main():
    layout,_ = metadata()
    first,full = read('T099',layout)
    keys = rank(first)
    train = collect(events(first),keys,layout)
    templates = suite(train)
    output = dict(templates=templates,train={k:describe(train[k],templates) for k in KS})
    for run in ('T099','T073'):
        if run=='T073':
            first,full = read(run,layout)
        shapes = collect(events(full,len(first)),keys,layout)
        output[run] = {k:describe(shapes[k],templates) for k in KS}
        for k,want in zip(KS,[(5227,6588,15458),(9807,12305,26939)] if run=='T099' else
                             [(12183,15269,35255),(22218,28000,60008)]):
            t = output[run][k]['totals']
            require(tuple(t[key] for key in ('visits','groups','assignments'))==want,'T151 replay')
    print(json.dumps(output,indent=2))


if __name__=='__main__':
    main()
