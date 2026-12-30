"""Only read a completed, separately acknowledged T354. Never return identifiers in a report."""
import sys,json,hashlib
from pathlib import Path
LAB=Path(__file__).resolve().parents[2];sys.path.insert(0,str(LAB))
from probes.gsq_reader.decode import load
from probes.gsq_router import check
ROOT=LAB/'.scratch/T354'; RUN=ROOT/'serial'

def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()

def accepted():
    m=RUN/'complete.json';r=json.loads(m.read_bytes());a=r.pop('acceptance')
    assert a['requires_launcher_exit']==a['service_exit']==0
    assert (ROOT/'lead-exit0').read_text().strip()==digest(m)
    assert digest(ROOT/'launch.sha256')==a['pin'] and a['postflight_sha256']==digest(ROOT/'postflight.json')
    assert a['candidate_sha256']==digest(RUN/'candidate.json') and json.loads((RUN/'candidate.json').read_bytes())==r
    post=json.loads((ROOT/'postflight.json').read_bytes());assert not (post['errors'] or post['signal'] or post['failure'] or post['exit'])
    assert r['plan']=='5bee5d7338b8bed1d6e737dbb633810ec2289e09198c0d03cf82de8a557cb28b'
    assert len(r['cases'])==8 and len(r['receipts'])==32
    return r

def one(r,i):
    case=r['cases'][i];assert case['case']==i
    f=RUN/f'{i}C'/'gsq.bin'
    assert digest(f)==case['capture']==digest(RUN/f'{i}R'/'gsq.bin')
    rows=load(f,i);assert digest(f)==case['capture']
    return rows

def audit():
    assert __debug__ and digest(Path(check.__file__))=='5e534e41b39d231f0dde99acdc3f535996c57c315f978d839ae9717a5f8ba90e'
    r=accepted();basis=None;stats=[]
    for i in range(8):
        rows=one(r,i)
        if not i:basis=rows[0]
        assert rows[0]==basis
        stats.append(check.validate(rows))
    assert accepted()==r
    out=dict(rows=sum(s['rows'] for s in stats),max_error=max(s['max_weight_abs_error'] for s in stats),
             min_gap=min(s['min_selected_score_gap'] for s in stats),complete=digest(RUN/'complete.json'))
    with (ROOT/'router.json').open('x') as f:json.dump(out,f,allow_nan=False)
    print(out)

if __name__=='__main__':audit()
