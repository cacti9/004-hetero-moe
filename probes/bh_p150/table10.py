"""Strict offline Phase 10 replay. No serving or generated code execution."""
import sys,json,re,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run10 as h
from run10 import base,need,sha,svc

def replay(label,ref):
    # Each pack loads its own frozen checker modules in a fresh interpreter.
    m=h.make(label);p=m.root;sub=p/'0';text=svc.engine_log(sub)
    log=(p/'trace.log').read_text().splitlines();receipt=p/'complete.json'
    need(log[-1]=='PASS T406 '+label+' '+sha(receipt),'run seal')
    data=json.loads(receipt.read_bytes());r,=data['runs'];mode=r['arm'];rows=r['rows'];names=list(rows)
    need(data['plan']==m.pin and names==m.plan['plans']['forward'] and json.loads((sub/'run.json').read_bytes())==r,'plan')
    need(r['exe']==h.variants[h.variant][mode] and r['exe']==sha(h.runtime/'bin/basalt') and sha(h.runtime/h.pyfile)==h.tap_hash(mode),'engine')
    need(not (sub/'auth').exists() and m.A.check_logs(sub,rows)==r['stats'] and r['stats']['drops']==0,'logs')
    need(all(r[k]==v for k,v in m.details(text,mode).items()),'route replay')
    samples=[json.loads(x) for x in log if x.startswith('{"sample"')];tt=[list(map(int,x.split()[1:3])) for x in log if x.startswith('TT ')]
    need(samples and tt and all(not s['swap'] and not any(s['events'][k] for k in ('max','oom','oom_kill')) for s in samples),'resources')
    counts=list(map(int,re.findall(r'basalt serve: prompt .*?, (\d+) generated in ',text)))
    proto=(sub/'protocol').read_text().splitlines();seq=[]
    for line in proto:
        f=line.split();need((f[0]=='T' and len(f)==2) or f[:2]==['BT','0'],'protocol framing')
        seq.extend(map(int,f[1:] if f[0]=='T' else f[2:]))
    need(len(seq)==sum(counts) and len(counts)==len(names),'engine ID totals')
    offset=0;first=[];ids={};last=r['snapshots']['ready']['at']
    for j,k in enumerate(names):
        raw=(sub/f'{j:03}.json').read_bytes();v=json.loads(raw)
        need(m.w.sha(raw)==r['hashes'][j] and m.A.client.validate(m.plan['rows'][k],v)==rows[k] and last<v['start_ns'],'client replay')
        last=v['observed_end_ns'];ids[k]=seq[offset:offset+counts[j]];offset+=counts[j]
        need(ids[k]==json.loads((sub/(k+'.ids')).read_bytes()),'native token stream')
        if ref:
            a=ref[k];b=ids[k];first.append('=' if a==b else next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b))))
    need(last<r['snapshots']['last']['at']<r['end'],'snapshot')
    warm=[rows[k] for k in ('S1','S2')];wins=sum(v['windows'] for v in warm)
    print(label,sha(receipt),'ready %.3f rate %.3f accepted %.4f emitted %.4f'%((r['snapshots']['ready']['at']-r['start'])/1e9,1024000/sum(v['ms'] for v in warm),sum(v['accepted'] for v in warm)/wins,(1024-2)/wins),'ttft',*[round(rows[k]['ttft'],3) for k in names], 'first-diff',first,'native',offset,'samples',len(samples),'peak',round(max(x['peak'] for x in samples)/2**30,3),'maxC',max(map(max,tt))/1000,'protocol',sha(sub/'protocol'))
    if h.variant.startswith('audit'):
        events=[]
        for j,part in enumerate(text.split('basalt serve: prompt ')[:3]):
            need(part.count('BH150R WINDOW ')==1 and 'first=1' in part,'solo handoff')
            sent=1;prev=0
            for line in re.findall(r'BH150R BATCH .*',part):
                d={k:int(v) for k,v in re.findall(r'(\w+)=(-?\d+)',line)}
                need(d['index']==sent and d['slot']==0 and d['mode']==5 and 1<=d['T']<=d['most']==8 and not d['grammar'],'window')
                n=(5 if h.variant=='auditFull' else max(2,min(prev,5))) if prev else 0
                need(d['offered'] in (0,n) or (n>=4 and d['offered']==7),'drafts_ahead')
                d['ds']=n if d['offered'] else 0;events.append(d);prev=d['T'];sent+=d['emitted']
            need(sent==counts[j],'round tokens')
        q=events;hist=collections.Counter(x['T'] for x in q);fives=[x for x in q if x['offered']==5];full=[x for x in fives if x['T']==6 and not x['suffix']]
        print('coding',len(q),'hist',*[hist[i] for i in range(1,9)],'accepted+emitted',sum(x['accepted'] for x in q),sum(x['emitted'] for x in q),'suffix',sum(x['suffix'] for x in q),'extended offers',sum(x['offered']>5 for x in q),'shrink5',sum(x['pick']<6 for x in fives),len(fives),'pure5/5',sum(x['accepted']==5 for x in full),len(full))
    return ids

if __name__=='__main__':
    if len(sys.argv)==1:
        for mode in h.modes:h.sp.run([sys.executable,'-IB',__file__,mode],check=True)
    else:
        mode=sys.argv[1];ref=replay(mode+'.p9',None)
        for v in ['fast','p9.repeat','audit10','audit10.fixed.suffix4','auditFull']:
            label=mode+'.'+v
            if (base/'T406'/label/'complete.json').exists():replay(label,ref)
