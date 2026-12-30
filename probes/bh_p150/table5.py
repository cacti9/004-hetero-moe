"""Summarize T383 only after validating the sealed raw responses, exits and ratings."""
from pathlib import Path
import ast,json,re,statistics as st,sys
lab=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(lab/'.scratch/T383'))
import summarize as replay

def main():
    plan,runs,answers=replay.replay();root=replay.root
    grades=json.loads((lab/'probes/bh_p150/review5.json').read_bytes())
    assert set(grades)=={key for group in answers.values() for key in group} and set(grades.values())<={0,1}
    trace=(root/'trace.log').read_text().splitlines(); assert trace[-1]=='PASS T383'
    tt=[ast.literal_eval(x[3:])[0] for x in trace if x.startswith('TT ')]
    print('TT maxima',list(map(max,zip(*tt))))
    arms='ADBC';data=[]
    for i,r in enumerate(runs):
        rows=r['rows'];snap=r['snapshots'];m=replay.metrics(r);arm=r['arm']
        log,=(root/str(i)).glob('.cache/basalt/*/engine.log');text=log.read_text()
        assert [int(x) for x in re.findall(r'prefill chunk of (\d+) tokens',text) if int(x)>1000]==([1024,1022,7999] if i<4 else [7999,1024,1022])
        assert all(rows[k]['tokens']==1536 for k in ('S1','S2'))
        assert r['argv'][r['argv'].index('--resident-budget-gib')+1]==('53.50' if arm=='C' else '59.50')
        assert m['tier']['ram']==(192 if arm=='C' else 213) and set(m['attached'])=={(30,55)}
        assert r['stats']['drops']==0
        loads=re.findall(r'BH loaded width=75 bytes=29859840000 seconds=([\d.]+)',text)
        parts=re.findall(r'BH global layers=40 experts=1500 read_s=([\d.]+) pack_write_s=([\d.]+) write_s=([\d.]+)',text)
        dup=re.findall(r'BH dup replacements=(\d+) evictions=(\d+)',text)
        assert len(dup)==int(arm in 'BC') and len(parts)==len(loads)==int(arm!='A')
        io,both,write=map(float,parts[0]) if parts else (0,0,0)
        changed,evicted=map(int,dup[0]) if dup else (0,0)
        vals=dict(warm=m['warm'],py=m['separate'][0],rust=m['separate'][1],short=m['short_ttft'],L2=m['L2'][0],L8=m['L8'][0],p2=m['L2'][1],p8=m['L8'][1],refills=m['refills'],reads=m['engine_request_gib'],hot_reads=m['hot_read_gib'],pss_ready=m['pss_gib'][0],pss_warm=m['pss_gib'][1],pss_final=m['pss_gib'][2],ready=(snap['ready']['at']-r['start'])/1e9,load=float(loads[0]) if loads else 0,io=io,quarter=both-write,write=write,startup_reads=m['startup_read_gib'],requests=sum(v['e2e'] for v in rows.values()),elapsed=m['elapsed'],accept=m['warm_acceptance']*100,changed=changed,evicted=evicted,correct=sum(grades[v['review']] for v in rows.values() if 'review' in v))
        print(i,arm,' '.join(f'{k}={v:.3f}' for k,v in vals.items()),r['peer']);data.append(vals)
    print('A D B C; offsets and % vs A, then B vs D %')
    for k in data[0]:
        f=st.harmonic_mean if k=='warm' else st.mean
        a,d,b,c=[f([data[i][k],data[7-i][k]]) for i in range(4)]
        print(k,*(round(v,3) for v in (a,d,b,c,d-a,b-a,c-a)),*(round(100*(v/a-1),2) for v in (d,b,c) if a),round(100*(b/d-1),2) if d else '-')
    for i in range(1,7):
        stock=data[0 if i<4 else 7]
        print(i,'matched %', {k:round(100*(data[i][k]/stock[k]-1),2) for k in ('warm','L2','L8','reads')})
    print('unique',len(grades),'identical 8/8',[k for k,g in answers.items() if len(g)==1])
if __name__=='__main__':main()
