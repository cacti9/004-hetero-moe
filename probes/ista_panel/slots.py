"""T242 offline receipt checks and paired inference-free summaries; no payload or logits."""
import hashlib
import json
from pathlib import Path
from statistics import fmean, stdev

BASE=Path(__file__).resolve().parents[2]/'.scratch'
PINS=['55ce93d4df19b0d76fc5e4ec66a6e2106c8400c058e3034d9302945aed3ee159',
      '9657aba418c23f3a2e10e9dfcb409f932b4edbb9c5142234d7907cd771ecd3b5']
PLAN='3a8014079dd5ace1e04a2bafdb16a54448be81f8f40389fbbd10a149a76a1643'
ORDER='B5 A5 A3 B3 A7 B7 B4 A4 A1 B1 B2 A2 A6 B6 B8 A8'.split()

def need(ok):
    if not ok: raise ValueError('receipt mismatch')

def read(path,pin):
    raw=path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==pin)
    return raw

def cohort(rep,plan):
    root=BASE/f'T242/r{rep}'
    data=json.loads(read(root/'panel/complete.json',PINS[rep-1]))
    acceptance=data.pop('acceptance')
    post=json.loads(read(root/'postflight.json',acceptance['postflight_sha256']))
    need(post['exit']==0 and post['launch_pin']==acceptance['pin'] and not any(post[k] for k in ('failure','errors','signal')))
    need(data==json.loads(read(root/'panel/candidate.json',acceptance['candidate_sha256'])))
    need(data['models']==['8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae']*2 and data['replicate']==rep and data['panel_sha256']==PLAN)
    order=ORDER if rep==1 else ORDER[::-1]
    out={}
    for label,x in zip(order,data['launches'],strict=True):
        j=x['case']-1; arm=x['arm'];case=plan[j]; tier=x['tier']; n=len(case['ids'])
        need(label==arm+str(j+1) and tier['primary']==33 and tier['slots']==(57 if arm=='A' else 53))
        folder=root/'panel'/label
        r=json.loads((folder/'receipt.json').read_bytes())
        need(r['logits']==x['logits'] and r['exit']==0 and r['lookups']==n*240==x['lookups'] and all(tier[k]==v for k,v in r['tier'].items()))
        need(r['score']==data['cases'][j][arm.lower()])
        read(folder/'stderr',r['stderr'])
        lines=read(folder/'stdout',r['stdout']).splitlines()[1:]
        need(len(lines)==n and all(row.startswith(f'R {i} '.encode() if i<n-1 else b'T ') for i,row in enumerate(lines)))
        picks=[int(line.split()[-1]) for line in lines]
        out[j,arm]=dict(hash=x['logits'],picks=picks,nll=r['score']['mean_answer_nll'],tier=tier)
    return out

def main():
    plan=json.loads(read(BASE/'T227/panel.json',PLAN))
    first,second=[cohort(rep,plan) for rep in (1,2)]
    prior=json.loads(read(BASE/'T228/panel/complete.json','778dd2e9f5fde66f4f53953f28170eb0aaf79587ff91f90a11215038fa1dfeb8'))
    deltas=[]; same=0; base=0; totals=[0]*3
    for j,case in enumerate(plan):
        a,b=[first[j,k] for k in 'AB']
        same+=sum(all(first[j,k][v]==second[j,k][v] for v in ('hash','picks','nll')) for k in 'AB')
        base+=int(all(x['logits']==a['hash'] for x in prior['launches'] if x['case']==j+1))
        diff={i+1 for i,(u,v) in enumerate(zip(a['picks'],b['picks'],strict=True)) if u!=v}
        counts=[len(diff)]+[len(diff.intersection(case[k])) for k in ('answer_indices','eos_indices')]
        totals=[v+w for v,w in zip(totals,counts)]
        deltas.append(b['nll']-a['nll'])
        print(j+1,*(round(v,6) for v in (a['nll'],b['nll'],deltas[-1])),counts, [c[j,k]['tier']['ram'] for c in (first,second) for k in 'AB'])
    print('same across repeats, prior baseline, differences:',same,base,totals)
    print('mean, mean absolute, SD, max absolute, without case 8:', fmean(deltas),fmean(map(abs,deltas)),stdev(deltas),max(map(abs,deltas)),fmean(deltas[:7]))
    for c in (first,second):
        print('A/B read counts', [sum(c[j,k]['tier']['reads'] for j in range(8)) for k in 'AB'])

if __name__=='__main__': main()
