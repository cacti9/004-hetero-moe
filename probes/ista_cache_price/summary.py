"""T334 aggregate display, only after observed launcher success. No payloads."""
from pathlib import Path
import hashlib,json,statistics,re
ROOT=Path(__file__).resolve().parents[2]/'.scratch/T334'
DIR=ROOT/'serial'
PIN='c60e42bf01e09140abc4edb30c8e84e075ab139c9c4e9420966d5c8c0bddcd90'

def read(path,sha):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:raise ValueError(path)
    return json.loads(data)


def main():
    data=(DIR/'complete.json').read_bytes(); print('complete sha',hashlib.sha256(data).hexdigest())
    h=json.loads(data); a=h.pop('acceptance')
    assert a['pin']==PIN and a['service_exit']==0 and h==read(DIR/'candidate.json',a['candidate_sha256'])
    pf=read(ROOT/'postflight.json',a['postflight_sha256'])
    assert pf['exit']==0 and not any(pf[k] for k in ('errors','failure','signal'))
    assert h['order']=='SOABDCEFFECDBA'
    print('run | early/late child PSS GiB | counts | bracket ms max | last watch / full→end ms | prompt ms | first–last PSS s')
    for i,(label,sha) in enumerate(zip(h['order'],h['receipts'],strict=True)):
        d=DIR/f'{i}{label}';r=read(d/'receipt.json',sha); b=r['boundary'];mem=r['memory']
        assert r['exit']==0 and r['logits']==h['logits'] and r['ledger']==h['table'][label]
        err=(d/'stderr').read_bytes();assert hashlib.sha256(err).hexdigest()==r['stderr']
        prompt=int(re.search(rb'basalt generate: prompt (\d+) ms',err)[1])
        bins=[[pss for _,_,x,y,pss in mem if lo*517120<=x<=y<=hi*517120] for lo,hi in ((40,200),(210,375))]
        assert min(map(len,bins))>=2 and [statistics.median(v) for v in bins]==r['bin_pss']
        print(f'{i}{label}',*[f'{v/2**30:.4f}' for v in r['bin_pss']],*[len(v) for v in bins],
              round(max(y-x for x,y,*_ in mem)/1e6,2),*[round((r['end_ns']-b[k])/1e6,2) for k in ('last_watch_ns','cut_ns')],prompt,
              *[round((v-r['start_ns'])/1e9,3) for v in (mem[0][0],mem[-1][1])],sep=' | ')
    print('table',h['table']);print('decisions',h['decisions'])
    for key in ('AD','AF','CD','EF'):print(key,h['metrics'][key])
if __name__=='__main__':main()
