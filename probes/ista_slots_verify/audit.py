#!/usr/bin/env python3
"""Independent CPU-only audit of frozen receipts, logs and token plan; aggregate output only."""
import hashlib, json, re, statistics as st
from pathlib import Path
from collections import Counter
R=Path(__file__).resolve().parents[2]/'.scratch'
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_bytes())
def check(x, message):
    if not x: raise AssertionError(message)
planpath=R/'T227/panel.json'; plan=load(planpath)
check(digest(planpath)=='3a8014079dd5ace1e04a2bafdb16a54448be81f8f40389fbbd10a149a76a1643','plan')
priorpath=R/'T228/panel/complete.json'
check(digest(priorpath)=='778dd2e9f5fde66f4f53953f28170eb0aaf79587ff91f90a11215038fa1dfeb8','prior')
prior=load(priorpath); runs=[]
for rnd in (1,2):
 root=R/f'T242/r{rnd}'; cpath=root/'panel/complete.json'; c=load(cpath)
 pins=[line.split() for line in (root/'exit-zero').read_text().splitlines()]
 check(len(pins)==2 and all(digest(R.parent/p)==h for h,p in pins),'exit seal')
 check(c['panel_sha256']==digest(planpath),'panel bind')
 acc=c['acceptance']; check(digest(root/'panel/candidate.json')==acc['candidate_sha256'] and digest(root/'postflight.json')==acc['postflight_sha256'],'acceptance')
 post=load(root/'postflight.json'); check(post['exit']==0 and not any(post[k] for k in ('failure','errors','signal')),'postflight')
 entries={}
 for x in c['launches']:
  i=x['case']-1; arm=x['arm']; item=plan[i]; p=root/'panel'/f'{arm}{i+1}'; rec=load(p/'receipt.json'); t=rec['tier']
  check(rec['exit']==0 and all(digest(p/k)==rec[k] for k in ('stdout','stderr')),'log hashes')
  check(rec['logits']==x['logits'] and rec['score']==c['cases'][i][arm.lower()] and all(x['tier'][k]==v for k,v in t.items()),'receipt bind')
  lines=(p/'stdout').read_text().splitlines(); rows=lines[1:]; n=len(item['ids'])
  check(len(rows)==n and all(re.fullmatch(fr'R {j} \d+',s) for j,s in enumerate(rows[:-1])) and re.fullmatch(r'T \d+',rows[-1]),'stdout format')
  picks=[int(s.split()[-1]) for s in rows]; err=(p/'stderr').read_text()
  def m(pattern):
   v=re.findall(pattern,err); check(len(v)==1,'tier line'); return tuple(map(int,v[0])) if isinstance(v[0],tuple) else int(v[0])
  ram=m(r'RAM expert tier [\d.]+ GiB \((\d+) of 384 experts per layer\)')
  slots,primary=m(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside')
  seed,total=m(r'VRAM expert tier seed: (\d+) of (\d+) copy slots filled')
  look,drops=m(r'TIER final: (\d+) lookups:.*?dropped (\d+),')
  reads=m(r'TIER final: (\d+) experts read into the RAM tier')
  check((ram,slots,primary,reads)==(t['ram'],t['slots'],t['primary'],t['reads']) and t['file']==351-ram and slots==({'A':57,'B':53}[arm]) and primary==33 and seed==total==({'A':960,'B':800}[arm]) and look==rec['lookups']==n*240 and drops==0,'tier')
  ans=item['answer_indices']; gold=item['ids']; mis=[k for k,j in enumerate(ans) if picks[j-1]!=gold[j]]
  check(rec['score']['first_mismatch']==(mis[0] if mis else None) and rec['score']['exact']==(not mis),'score greedy')
  entries[i,arm]=(picks,rec,item)
 check(len(entries)==16,'cohort size'); runs.append((entries,c))
counts=Counter(); first=[]; lengths=0
for i in range(8):
 a,ar,item=runs[0][0][i,'A']; b,br,_=runs[0][0][i,'B']; lengths+=len(a)
 for arm in 'AB':
  p,r,_=runs[0][0][i,arm]; q,s,_=runs[1][0][i,arm]
  check(p==q and r['logits']==s['logits'] and r['score']==s['score'],'repeat')
 check(ar['logits']!=br['logits'],'cross hash')
 check(all(x['logits']==ar['logits'] for x in prior['launches'] if x['case']==i+1),'prior hash')
 first.append(ar['score']['first_mismatch'])
 for j,(u,v) in enumerate(zip(a,b)):
  if u==v: continue
  counts['full']+=1
  k=j+1
  if k in item['answer_indices']:
   counts['answer']+=1; gold=item['ids'][k]
   counts['right-wrong' if u==gold else 'wrong-right' if v==gold else 'wrong-wrong']+=1
  if k in item['eos_indices']: counts['eos']+=1
for metric in ('mean_answer_nll','mean_alnum_nll','eos_nll'):
 vals=[[runs[0][0][i,k][1]['score'][metric] for i in range(8)] for k in 'AB']; d=[b-a for a,b in zip(*vals)]
 summary=runs[0][1]['metrics'][metric]
 for key,val in [('a',st.mean(vals[0])),('b',st.mean(vals[1])),('mean_delta',st.mean(d)),('mean_abs_delta',st.mean(map(abs,d))),('sample_sd',st.stdev(d)),('max_abs_delta',max(map(abs,d)))]: check(abs(summary[key]-val)<1e-12,'stat')
 order=[x['arm']+str(x['case']) for x in runs[0][1]['launches']]
 groups={k:st.mean(d[i] for i in range(8) if order.index(k+str(i+1))<order.index(('B' if k=='A' else 'A')+str(i+1))) for k in 'AB'}
 for k in 'AB': check(abs(groups[k]-summary['first_arm_means'][k])<1e-12,'order statistic')
 print(metric, 'A B delta abs SD max first-A first-B',*[round(v,9) for v in (st.mean(vals[0]),st.mean(vals[1]),st.mean(d),st.mean(map(abs,d)),st.stdev(d),max(map(abs,d)),groups['A'],groups['B'])])
 if metric=='mean_answer_nll': print('excluding case 8 delta',round(st.mean(d[:7]),9))
print('picks',dict(counts),'of',lengths,'first misses',first,'exact 0/8 both')
for e,c in runs:
 print('reads A B',*[sum(e[i,k][1]['tier']['reads'] for i in range(8)) for k in 'AB'], 'lookups A B',*[sum(e[i,k][1]['lookups'] for i in range(8)) for k in 'AB'])
print('16 repeat hashes/picks/scores identical; 8 cross hashes differ; 8 baseline hashes match')
