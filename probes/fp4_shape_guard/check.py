"""T168. CPU-only shape audit. No trace-derived records or addresses in output."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import ista_mixed_replay as replay
from ista_mixed_replay import require, MX

PIN='b9761d8d944888a0b8de5b568f7e4b24e1f1580d'
IQ={(19,19),(19,16),(16,16),(19,22),(19,17),(19,29)}
BLOCK={16:66,17:74,19:50,22:82,29:56}

def sources():
    # Read only committed kernel source, never invoke a toolkit.
    def source(name):
        return subprocess.check_output(['git','--no-replace-objects','-C',str(ROOT/'.scratch/T003/basalt'),
            'show',PIN+':src/kernels/cuda/'+name],text=True)
    formats=source('iq_kernels_formats.cuh')
    for role,types in [('GU',{16,19,39}),('D',set(BLOCK)|{39})]:
        macro=next(x for x in formats.splitlines() if x.startswith('#define '+role+'_FMTS('))
        for t in types:
            require(f'X({t})' in macro and f'kSplit<{t}> = true' in formats,'missing grouped type')
            qk,ipb=map(int,re.search(r'struct Fmt<'+str(t)+r'> .*?qk = (\d+), ipb = (\d+)',formats).groups())
            require((qk,ipb)==((32,2) if t==39 else (256,8)),'block calls')
    for name,keys in {
        'iq_kernels.cu':['cap_groups >= 2 && cap_entries >= 8','cap_groups >= 4 || cap_entries >= 4 * cap_groups'],
        'iq_kernels_launch.cuh':['g_dec_gy = 24','gu2_usable(L, 160)','native_down_mxfp4_cpasync_kernel<72, true>'],
        'iq_kernels_multi.cuh':['GRP_NC = 6'], 'gu2.cuh':['KC == 160 ? 3 : 6','Fmt2<19>', 'Fmt2<16>'],
        'iq_kernels_down.cuh':['kDownSub8Calls = 72'], 'mxfp4_cpasync.cuh':['kDownEnt = 4','kGuEnt = GRP_NC']
    }.items():
        text=source(name)
        require(all(x in text for x in keys),'source contract')

@lru_cache(None)
def geometry(fmt):
    require(fmt in IQ or fmt==MX,'unsupported pair')
    g,d=fmt
    gr,dr=(160*17,72*17) if fmt==MX else (20*BLOCK[g],9*BLOCK[d])
    size=2*2304*gr+5120*dr
    require(size%256==0 and gr%4==0 and dr%2==0,'stride')
    if fmt==MX:
        require(5120%512==0 and gr%16==0 and (16*dr)%16==0 and (72*36)%16==0,'cp alignment')
    return gr,dr,size

def dispatch(fmt,n,e):
    geometry(fmt)
    if fmt!=MX: return 'gu2_sub8'
    return 'cp' if n>=2 and e>=8 and (n>=4 or e>=4*n) else 'multi'

def aligned(x): return (x+255)&~255

def guard(plan,width,*,caps=None,path=None,output_rows=48,scratch=1451520,slot=1024):
    fmt,n,e,raw=plan
    require(1<=width<=8 and 1<=n<=e<=6*width and (caps is None or caps==(n,e)),'exact caps')
    require(len(raw)==4*(3*n+2+2*e) and len(raw)<=slot<=1024 and slot%256==0,'plan size')
    require(3*aligned(e*2304*4)+aligned(e*72*36)<=scratch,'scratch')
    actual=dispatch(fmt,n,e)
    require(path is None or path==actual,'wrong launch family')
    ptr=struct.unpack_from(f'<{n}Q',raw)
    require(len(set(ptr))==n and all(p and p%256==0 for p in ptr),'address')
    w=struct.unpack_from(f'<{n+2+2*e}I',raw,8*n)
    require(w[0]==0 and w[n]==e and w[n+1]==n,'local starts')
    dst=w[n+2:n+2+e]; tok=w[n+2+e:]
    require(len(set(dst))==e and max(dst)<min(6*width,output_rows) and all(d//6==t for d,t in zip(dst,tok)),'global output')
    # Exact gy cap; each logical group is reached once even past 24. Check both column loop tails.
    gy=min(n,24)
    gu=6 if fmt==MX else 3
    down=4 if actual=='cp' else 6
    for y in range(gy):
        for g in range(y,n,gy):
            a,b=w[g],w[g+1]
            require(0<=a<b<=e and b-a<=width and all(tok[j]>tok[j-1] for j in range(a+1,b)),'group tokens')
            for step in (gu,down):
                require(sum(min(step,b-j) for j in range(a,b,step))==b-a,'tail')
    return actual

def fixtures():
    replay.selfcheck()
    for lengths,want in [([8],'multi'),([4,3],'multi'),([1,7],'cp'),([5,4,2],'multi'),([5,4,3],'cp'),([2]*4,'cp')]:
        groups=replay.routes(lengths+[1]*(48-sum(lengths)),8)
        guard(replay.pack(MX,list(range(len(lengths))),groups),8,path=want)
    full=replay.routes([1]*48,8)
    for f in IQ|{MX}: guard(replay.pack(f,list(range(48)),full),8)
    small=replay.pack((19,19),[47],full)
    large=replay.pack((19,16),list(range(48)),full)
    require(len(large[-1])==968,'full extent')
    for plan,kw in [(small,dict(output_rows=1)),(large,dict(slot=512)),(large,dict(scratch=1451519)),
                    (small,dict(caps=(4,8))),(small,dict(path='cp')),(( (16,29),*small[1:]),{}),
                    (replay.pack(MX,[0],[[0,1]]),{}),(replay.pack(MX,[0],[[0,6,12,18,24,30,36,42]]),dict(path='cp'))]:
        try: guard(plan,8,**kw)
        except ValueError: continue
        raise ValueError('negative accepted')

def cell(records,keys,layout,expected):
    visits=Counter(); plans=Counter(); families=Counter(); coverage=Counter(); arms=Counter()
    for r in records:
        layer=r['layer']; items=r['groups']; width=r['rows']
        chosen=[i for i,(expert,_,_) in enumerate(items) if (layer,expert) in keys]
        if not chosen: continue
        _,g,d,_,size=layout[layer]; fmt=(g,d)
        require(fmt in IQ and geometry(fmt)[2]==size,'layer geometry')
        groups=replay.routes([m for _,m,_ in items],width)
        main=[i for i,(_,_,t) in enumerate(items) if t=='main']
        rest=[i for i in main if i not in chosen]; union=sorted(rest+chosen)
        remote=set(chosen)-set(main)
        require(all(items[i][2]=='ram' for i in remote),'tier')
        def inverted(ids): return any(groups[i][0]>groups[j][0] for i,j in zip(ids,ids[1:]))
        cp=False
        for arm,buckets in [('old',[(fmt,main)]),('resident',[(fmt,union)]),
                            ('split',[(fmt,rest),(fmt,chosen)]),('mixed',[(fmt,rest),(MX,chosen)])]:
            out=[None]*(6*width)
            for f,ids in buckets:
                if not ids: continue
                plan=replay.pack(f,ids,groups)
                _,n,e,b=plan
                family=guard(plan,width)
                replay.scatter(plan,groups,ids,fmt,width,out)
                arms[arm]+=1
                families[f'{f[0]}/{f[1]} {family}']+=1
                cp |= family=='cp'
                ragged=len({len(groups[i]) for i in ids})>1
                oldshape=(f in {(19,19),MX} and (n==1 or (f==(19,19) and n in (3,4))) and e in (n,2*n,4*n,8*n))
                plans.update(calls=1,strided=n>24,ragged=ragged,over32=e>32,over512=len(b)>512,
                             past_local_ne=max(groups[i][-1] for i in ids)>=e,
                             t161_shape=oldshape,t161_ragged=oldshape and ragged)
            require(sum(v is not None for v in out)==sum(len(groups[i]) for i in (main if arm=='old' else union)),'coverage')
        visits.update(affected=1,single=width==1,ram=bool(remote),empty_rest=not rest,empty_old=not main,
                      reorder_all=inverted(range(len(items))),reorder_old=inverted(main),cp=cp,
                      strided=len(union)>24,over32=sum(len(groups[i]) for i in union)>32)
        if width>1 and not remote and rest:
            family='cp' if cp else 'multi'
            coverage[f'{g}/{d} {family}']+=1
    require(visits['affected']==expected['stats']['visits'] and visits['cp']==expected['stats']['cp_envelope'] and
            visits['single']==expected['stats']['single'] and visits['ram']==expected['stats']['ram_visits'] and
            all(arms[a]==c['calls'] for a,c in expected['arms'].items()),'T165 mismatch')
    return dict(visits=visits,plans=plans,families=families,window_main_rest=coverage)

def main():
    sources(); fixtures()
    expected=json.loads((ROOT/'.scratch/T165/aggregate.json').read_text())
    layout,_=replay.metadata(); first,data=replay.read('T099',layout); order=replay.rank(first)
    results={}
    for run in ('train','T099','T073'):
        if run=='T073': first,data=replay.read(run,layout)
        for k in (16,32):
            records=replay.events(first) if run=='train' else replay.events(data,len(first))
            results[f'{run}_{k}']=cell(records,set(order[:k]),layout,expected[run][str(k)])
    require(sum(c['plans']['calls'] for c in results.values())==expected['budget']['plan_checks']==406470,'total calls')
    print(json.dumps(dict(layout={f'{g}/{d}':geometry((g,d)) for g,d in sorted(IQ|{MX})},cells=results),indent=2))

if __name__=='__main__': main()
