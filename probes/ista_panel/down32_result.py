"""Offline T272 verification after external zero exit. Does not launch or assign status."""
import hashlib
import json
import math
import os
from pathlib import Path
import statistics as stats
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import ista_panel_guard as g
import down32_guard as d


def need(ok):
    if not ok:raise ValueError('T272 mismatched receipt')


def checked(file,sha):
    raw=file.read_bytes();need(hashlib.sha256(raw).hexdigest()==sha);return raw


def load(rep,pin,cases):
    root=ROOT/f'.scratch/T272/r{rep}';folder=root/'panel'
    checked(root/'launch.sha256',pin)
    need((root/'exit-zero').read_text()==''.join(f'{g.digest(root/p)}  {p}\n' for p in ('panel/complete.json','postflight.json')))
    report=json.loads((folder/'complete.json').read_bytes());accept=report.pop('acceptance')
    need(accept['pin']==pin and accept['service_exit']==accept['requires_launcher_exit']==0)
    need(report==json.loads(checked(folder/'candidate.json',accept['candidate_sha256'])))
    post=json.loads(checked(root/'postflight.json',accept['postflight_sha256']))
    need(post['launch_pin']==pin and post['exit']==0 and not any(post[k] for k in ('failure','signal','errors')))
    runs={};picks={}
    for i,arm in g.PINNED[rep]:
        case=cases[i-1];child=folder/(arm+str(i));r=json.loads((child/'receipt.json').read_bytes())
        d.verify_child(child,r,arm,len(case['ids']),g.p.env_for(child))
        args=g.cli.arguments(case,g.g.config.PACK,child/'raw',slot_pin=57);args[0]=str(d.ENGINE)
        need(hashlib.sha256(os.fsencode('\0'.join(args))).hexdigest()==r['argv_sha'])
        lines=checked(child/'stdout',r['stdout']).splitlines()[1:];ids=[int(x.split()[-1]) for x in lines]
        need(len(ids)==len(case['ids']))
        targets=case['answer_indices']+case['eos_indices'];miss=next((j for j,idx in enumerate(targets) if ids[idx-1]!=case['ids'][idx]),None)
        if miss==len(targets)-1:miss='eos'
        need(miss==r['score']['first_mismatch'])
        picks[i,arm]=ids
        r['tier']['promoted']=int(g.g.match(r'TIER final: \d+ lookups: .*; promoted (\d+), dropped 0,',(child/'stderr').read_text()))
        runs[i,arm]=r
    need(report==g.summarize(cases,runs,rep=rep,k32=True))
    return runs,picks,report


def main():
    pin=sys.argv[1];cases=g.panel.load(g.PLAN.read_bytes(),g.PIN)
    cohorts=[load(rep,pin,cases) for rep in (1,2)]
    for rep,(runs,picks,report) in enumerate(cohorts,1):
        print('round',rep,'exact',report['exact'])
        for arm in 'AB':
            rows=[runs[i,arm] for i in range(1,9)]
            print(arm,'totals', {k:sum(x['down32'][k] for x in rows) for k in ('jobs','other','tasks','rows','treated')},
                'ram homes',[x['tier']['ram'] for x in rows],'reads',sum(x['tier']['reads'] for x in rows))
        for i,case in enumerate(cases,1):
            a,b=(runs[i,k]['score'] for k in 'AB');diff={j+1 for j,(x,y) in enumerate(zip(picks[i,'A'],picks[i,'B'],strict=True)) if x!=y}
            print(i,*(round(z,8) for z in (a['mean_answer_nll'],b['mean_answer_nll'],b['mean_answer_nll']-a['mean_answer_nll'])),
                'first misses',a['first_mismatch'],b['first_mismatch'],'changed all/answers/eos',len(diff),*(len(diff.intersection(case[k])) for k in ('answer_indices','eos_indices')))
    for arm in 'AB':
        print(arm,'full hash repeats',sum(cohorts[0][0][i,arm]['logits']==cohorts[1][0][i,arm]['logits'] for i in range(1,9)))
    for k in g.panel.METRICS:
        metrics=[r['metrics'][k] for _,_,r in cohorts];ds=[stats.fmean(p) for p in zip(*(m['deltas'] for m in metrics),strict=True)]
        mean=stats.fmean(ds);sd=stats.stdev(ds);half=2.365*sd/math.sqrt(8)
        print(k,'control, treatment',*(stats.fmean(m[s] for m in metrics) for s in 'ab'),'mean, absmean, sd, maxabs',mean,stats.fmean(map(abs,ds)),sd,max(map(abs,ds)),
              'illustrative interval',(mean-half,mean+half) if sd else 'zero sample sd')
        print('order means',*[m['first_arm_means'] for m in metrics]);print('leave-one-out',[stats.fmean(ds[:j]+ds[j+1:]) for j in range(8)])
        print('max repeat changes',*[max(abs(cohorts[0][0][i,arm]['score'][k]-cohorts[1][0][i,arm]['score'][k]) for i in range(1,9)) for arm in 'AB'])


if __name__=='__main__':main()
