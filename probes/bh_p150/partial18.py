"""Read-only T436 validation for closed T389 sessions. Never produces complete.json."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched18 as h,table9 as t
from matched18 import c,need,sha


PINS=('cf901bb768ff0833172bdd449a6d53a7f457d34f119d3a9b8e12c06f5f68dc75',
      '10f511880c7ff077689a63b4c06246fd72334092415daeff9930a2743d3d9777',
      '4495f4485333c46f74921584b18ff14577dda2cfdcca2bafb39f8b65d7169d2d')
TRACE='1531675bf664bec19c4f412a5af101dd74c70569b2c28d8d32abd6f266db8ff5'

def closed(count):
    m=h.setup('speed',replay=True);m.audit_gate();root=m.root
    need(count in (1,2,3) and sha(root/'trace.log')==TRACE,'speed trace')
    need(not (root/'complete.json').exists() and not (root/'3/auth').exists() and (root/'3/server.log').stat().st_size==0,'unexpected fourth start')
    trace=(root/'trace.log').read_text().splitlines()
    end=next(i for i,l in enumerate(trace) if l==f'EXIT {count-1} 0')
    end=next(i for i,l in enumerate(trace) if i>end and l.startswith('{"sample": "post"'))
    trace=trace[:end+1];rows=[json.loads(line) for line in trace if line.startswith('{"sample"')]
    need(sum(x['sample']=='post' for x in rows)==count and all(x['swap']==0 and not any(x['events'][k] for k in ('max','oom','oom_kill')) for x in rows),'memory')
    free=[int(x.split()[1]) for x in trace if x.startswith('AVAILABLE ')]
    temps=[list(map(int,x.split()[1:3])) for x in trace if x.startswith('TT ')]
    need(len(free)==len(temps)==len(rows)-count and min(free)>=12*2**30 and all(0<t<80000 for pair in temps for t in pair),'live guards')
    for tag in ('PRESTART','ADMIT'):
        values=[int(x.split()[1]) for x in trace if x.startswith(tag+' ')]
        need(len(values)==count and min(values)>=80*2**30,'admission')
    auth=[x.split() for x in trace if x.startswith('APPROVED ')]
    need(len(auth)==count+1 and all(a[:4]==['APPROVED','speed',h.APPROVAL,c.CANDIDATE] and len(a)==5 and a[4].isdecimal() for a in auth),'approval')
    print('partial samples',len(rows),'peak/free GiB',max(x['peak'] for x in rows)/2**30,min(free)/2**30,'temperatures',*[max(col)/1000 for col in zip(*temps)])
    runs=[];last=0
    for i,(arm,order) in enumerate(m.schedule[:count]):
        sub=root/str(i);path=sub/'run.json';r=json.loads(path.read_bytes());m.A.g.config.ENGINE=c.RUNTIME[arm]/'bin/basalt'
        argv=m.A.argv_for(sub,c.s.dest);argv[argv.index('--python')+1]=str(h.DEST/'venv/bin/python')
        need(sha(path)==PINS[i],'run drift')
        need((r['arm'],r['mode'])==(arm,order) and r['argv']==argv and r['exe']==c.PINS[arm] and not (sub/'auth').exists(),'launch')
        need(last<r['start']<r['snapshots']['ready']['at'] and trace.count(f'EXIT {i} 0')==1,'chronology')
        need(set(r['opens'])==({m.b.A,m.b.B} if arm==c.DUAL else set()),'card opens')
        need(r['stats']==m.A.check_logs(sub,r['rows']) and not r['stats']['drops'],'logs')
        more=m.details(h.svc.engine_log(sub),arm);need(all(r[k]==v for k,v in more.items()),'accounting')
        need(list(r['rows'])==m.plan['plans'][order] and len(r['hashes'])==len(list(sub.glob('[0-9][0-9][0-9].json')))==17,'plan')
        clk=r['snapshots']['ready']['at']
        for j,(name,row) in enumerate(r['rows'].items()):
            raw=(sub/f'{j:03}.json').read_bytes();v=json.loads(raw)
            need(trace.count(f'RECEIVED {i} {j}')==1 and m.w.sha(raw)==r['hashes'][j] and clk<v['start_ns'] and m.A.client.validate(m.plan['rows'][name],v)==row,'stream')
            clk=v['observed_end_ns']
        need(clk<r['snapshots']['last']['at']<r['end'] and all(r['rows'][k]['tokens']==1536 for k in ('S1','S2')),'clock or length')
        last=r['end'];runs.append(r);print(i,sha(path),arm,order,r['shape'],t.speed(r))
    need(len({tuple(r['shape']) for r in runs})==1,'placement mismatch')
    if count>=2:need(runs[0]['chunks']==runs[1]['chunks'],'chunk mismatch')
    if count>=3:
        import table18
        print('dual pair',table18.summary(runs[1:3]));t.exposure(runs[1:3])
    return runs

if __name__=='__main__':closed(int(sys.argv[1]))
