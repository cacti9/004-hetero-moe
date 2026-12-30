"""T174: CPU-only two-order compact replay. Only aggregate counters leave memory."""
from collections import Counter
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ista_mixed_replay as rp
from ista_mixed_replay import MX, require
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'probes/fp4_shape_guard'))
from check import geometry, aligned, dispatch

ARMS = ('old','resident','split','mixed')


def checked(plans,buckets,groups,width,source,ordered,*,caps=None,slots=(0,1024),
            scratch=1451520,output_rows=48):
    """Validate actual serialized words against independent arm membership and route."""
    require(1<=width<=8 and 6*width<=output_rows<=48,'output width')
    require(len(plans)==len(buckets)<=2,'bucket count')
    require(len(slots)==2 and all(s%256==0 and 0<=s<=1024 for s in slots)
            and abs(slots[1]-slots[0])>=1024,'slot alias')
    if caps is not None:
        require(len(caps)==len(plans),'cap count')
    seen = set()
    output = [None]*48
    for z,((fmt,n,e,raw),(target,expected)) in enumerate(zip(plans,buckets)):
        require(fmt==target and fmt in (source,MX) and n==len(expected) and 0<n<=e<=width*6,'shape')
        expected_caps = (len(expected),sum(len(groups[i]) for i in expected))
        require((n,e)==expected_caps and (caps is None or caps[z]==expected_caps),'exact caps')
        require(len(raw)==4*(3*n+2+2*e)<=1024,'size')
        require(scratch>=3*aligned(e*9216)+aligned(e*2592),'scratch')
        size = geometry(fmt)[2]
        pointers = struct.unpack_from(f'<{n}Q',raw)
        words = struct.unpack_from(f'<{n+2+2*e}I',raw,8*n)
        require(words[0]==0 and words[n]==e and words[n+1]==n,'start endpoints')
        dst = words[n+2:n+2+e]
        tok = words[n+2+e:]
        last_first = -1
        for j,i in enumerate(expected):
            require(0<=i<len(groups) and i not in seen,'group alias')
            seen.add(i)
            base = rp.BASE+rp.STEP*(i+(rp.LIMIT if fmt==MX else 0))
            p = pointers[j]
            require(p%256==0 and base<=p and p+size<=base+size<=base+rp.STEP,'pointer extent')
            lo,hi = words[j],words[j+1]
            require(0<=lo<hi<=e and hi-lo==len(groups[i])<=width,'local starts')
            require(not ordered or dst[lo]>last_first,'first appearance')
            last_first = dst[lo]
            last = -1
            for u in range(lo,hi):
                d,t = dst[u],tok[u]
                require(d<6*width and t==d//6 and last<t,'token order')
                require(output[d] is None,'destination alias')
                require(d==groups[i][u-lo],'route mismatch')
                output[d]=(i,t,fmt)
                last = t
    return output


def tests():
    source=(19,16)
    groups = rp.routes([1,3,2,2]+[1]*16,4)
    # Both ragged and uniform have four groups/eight entries. Same caps do
    # not justify reinterpreting the group starts. A single IQ split is legal.
    ids = [0,1,2,3]
    plan = rp.pack(source,ids,groups)
    one = [(source,ids)]
    checked([plan],one,groups,4,source,False)
    uniform = rp.routes([2]*4+[1]*16,4)
    checked([rp.pack(source,ids,uniform)],one,uniform,4,source,False)
    def patch(p,j,x):
        buf = bytearray(p[-1]); struct.pack_into('<I',buf,4*j,x)
        return (*p[:-1],bytes(buf))
    def reject(ps,bs=one,gs=groups,ordered=False,**kw):
        nonlocal rejected
        try:
            checked(ps,bs,gs,4,source,ordered,**kw)
        except ValueError:
            rejected+=1
            return
        raise ValueError('invalid plan accepted')
    rejected=0
    reject([plan],gs=uniform)
    reject([patch(plan,9,2)])  # average-length reinterpretation
    reject([patch(plan,9,0)])
    reject([patch(plan,10,9)])
    reject([patch(plan,13,3)])
    reject([patch(plan,0,256)])  # aligned but overclaims allocation
    reject([patch(plan,2,0)])  # aliases pointer zero's group
    reject([patch(plan,14,24)])
    reject([patch(plan,22,4)])
    reject([plan],ordered=True)
    for cap in ((3,8),(4,7),(5,8),(4,9),(0,0)):
        reject([plan],caps=[cap])
    reject([plan],scratch=0)
    reject([plan],output_rows=23)
    reject([(*plan[:-1],plan[-1][:-4])])
    b=[(source,[0,1]),(MX,[2,3])]
    pair=[rp.pack(f,g,groups) for f,g in b]
    checked(pair,b,groups,4,source,False)
    reject(pair,b,slots=(0,512))
    reject(pair,b,caps=[(4,8),(4,8)])
    reject(pair[::-1],b)
    reject([pair[0],patch(pair[1],10,0)],b)  # second bucket writes first group's slot
    reject([pair[0],pair[0]],[b[0],b[0]])
    # Malformed reference too: equal tokens within a group, distinct slots.
    bad = [g[:] for g in groups]
    bad[1] = [6,7,18]
    reject([rp.pack(source,ids,bad)],gs=bad)
    return rejected


def cell(records,keys,layout,reference,arm_counts):
    totals = Counter()
    per_arm = {arm:Counter() for arm in ARMS}
    eligible = {fmt:Counter() for fmt in ('19/19','19/16')}
    for r in records:
        l,w,items = r['layer'],r['rows'],r['groups']
        chosen = {i for i,(e,_,_) in enumerate(items) if (l,e) in keys}
        if not chosen:
            continue
        _,a,b,_,size = layout[l]
        iq = (a,b)
        require(size==geometry(iq)[2],'v5 bytes')
        groups = rp.routes([n for _,n,_ in items],w)
        order = list(range(len(groups)))
        # Rediscover by a token-major scan, independent of per-bucket sorting.
        slots = [None]*(6*w)
        for i,g in enumerate(groups):
            for d in g:
                slots[d]=i
        first = list(dict.fromkeys(slots))
        require(sorted(first)==order,'rediscovery')
        main = {i for i,(_,_,t) in enumerate(items) if t=='main'}
        require(all(items[i][2]=='ram' for i in chosen-main),'selected tier')
        rest = main-chosen
        union = main|chosen
        shapes = {'old':[(iq,main)],'resident':[(iq,union)],'split':[(iq,rest),(iq,chosen)],
                  'mixed':[(iq,rest),(MX,chosen)]}
        entries = sum(len(groups[i]) for i in chosen)
        ordinary = dispatch(MX,len(chosen),entries)=='multi'
        is_ok = w>1 and chosen<=main and bool(rest) and ordinary and iq in ((19,19),(19,16))
        totals.update(visits=1,all_changed=first!=order,cp=not ordinary)
        if is_ok:
            scope = eligible[f'{a}/{b}']
            scope.update(visits=1,groups=len(chosen),rows=entries)
        tags = {}
        for arm in ARMS:
            counters = per_arm[arm]
            changed = False
            prev = None
            for ordered,sequence in ((False,order),(True,first)):
                buckets = [(f,[i for i in sequence if i in members]) for f,members in shapes[arm] if members]
                plans = [rp.pack(f,ids,groups) for f,ids in buckets]
                out = checked(plans,buckets,groups,w,iq,ordered)
                if ordered:
                    require(out==tags[arm],'order-dependent scatter')
                    for original,reordered in zip(prev,plans):
                        require(original[:3]==reordered[:3],'cap drift')
                        diff = original[-1]!=reordered[-1]
                        changed |= diff
                        counters['changed_calls'] += diff
                        ng = original[1]
                        counters['changed_starts'] += original[-1][8*ng:12*ng+4]!=reordered[-1][8*ng:12*ng+4]
                else:
                    prev = plans
                    tags[arm] = out
                    target = main if arm=='old' else union
                    for d,i in enumerate(slots):
                        fmt = MX if arm=='mixed' and i in chosen else iq
                        require(out[d]==((i,d//6,fmt) if i in target else None),'arm membership')
                    require(not any(out[6*w:]),'tail sentinel')
                    for f,ids in buckets:
                        ragged = len({len(groups[i]) for i in ids})>1
                        counters.update(calls=1,ragged=ragged)
                        if is_ok:
                            scope['ragged_calls'] += ragged
            counters['changed_visits'] += changed
            if is_ok:
                scope[arm+'_changed'] += changed
        require(tags['resident']==tags['split'],'split')
        if chosen<=main:
            require(tags['old']==tags['resident'],'resident')
    require(totals['visits']==reference['visits']['affected'] and
            totals['all_changed']==reference['visits']['reorder_all'] and
            per_arm['old']['changed_visits']==reference['visits']['reorder_old'] and
            totals['cp']==reference['visits']['cp'],'T168 visits')
    require(all(c['calls']==arm_counts[a]['calls'] for a,c in per_arm.items()),'T165 calls')
    require(sum(c['ragged'] for c in per_arm.values())==reference['plans']['ragged'],'T168 ragged')
    require(all(c['visits']==reference['window_main_rest'][f+' multi'] for f,c in eligible.items()),'T168 scope')
    return dict(totals=totals,arms=per_arm,eligible=eligible)


def main():
    rejected = tests()
    root = Path(__file__).resolve().parents[1]
    ref = json.loads((root/'.scratch/T168/aggregate.json').read_text())['cells']
    arms = json.loads((root/'.scratch/T165/aggregate.json').read_text())
    layout,_ = rp.metadata()
    first,data = rp.read('T099',layout)
    ranking = rp.rank(first)
    results = {}
    for run in ('train','T099','T073'):
        if run=='T073':
            first,data = rp.read(run,layout)
        for k in (16,32):
            label=f'{run}_{k}'
            records=rp.events(first) if run=='train' else rp.events(data,len(first))
            results[label] = cell(records,set(ranking[:k]),layout,ref[label],arms[run][str(k)]['arms'])
    print(json.dumps(dict(negative_tests=rejected,cells=results),indent=2))


if __name__=='__main__':
    main()
