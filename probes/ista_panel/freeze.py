"""T227: one-time authenticated tokenizer-only panel freeze + independent answer masks / logits check."""
from pathlib import Path
import hashlib
import math
import os
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
FOLDER=ROOT/'.scratch/T227'
PIN='43202beac89d2fc702f5c63f5c1a582e17a46814990bfe4d720eba8700516975'


def check(ok):
    if not ok: raise ValueError('panel acceptance mismatch')


def numeric(p,case):
    # Analytic softmax with one large correct logit and one calibrated rival.
    x=np.zeros((len(case['ids']),p.VOCAB),dtype=np.float32)
    expected={}
    for j,i in enumerate(case['answer_indices']+case['eos_indices']):
        v=case['ids'][i]; gold=10+j; other=12
        x[i-1,v]=gold; x[i-1,(v+1)%p.VOCAB]=other
        expected[i]=math.log1p((p.VOCAB-2+math.exp(other))*math.exp(-gold))
    for key,field in [('answer_indices','mean_answer_nll'),('alnum_indices','mean_alnum_nll'),('eos_indices','eos_nll')]:
        reference=math.fsum(expected[i] for i in case[key])/len(case[key])
        check(abs(p.score(case,x)[field]-reference)<1e-12)
    check(p.score(case,x)['first_mismatch']==0)
    for i in expected:x[i-1,case['ids'][i]]=60
    check(p.score(case,x)['exact'])
    x[-2,1]=0
    check(p.score(case,x)['first_mismatch']=='eos')
    return p.score(case,x)


def main():
    check(sys.argv[1:]==['--freeze'] and not FOLDER.exists())
    os.umask(0o077)
    check(hashlib.sha256(Path(__file__).with_name('panel.py').read_bytes()).hexdigest()==PIN)
    sys.path.insert(0,str(Path(__file__).parent))
    import panel as p
    a=p.build(); raw=p.blob(a); digest=p.digest(raw)
    check(p.load(raw,digest)==p.build())
    tok,_,_,_,_=p._codec()
    scores=[]; totals=[]
    for case,(question,answer) in zip(a,p.items(),strict=True):
        ids=case['ids']; chars=[tok.token_bytes(ids[i]) for i in case['answer_indices']]
        check(b''.join(chars)==answer.encode('ascii'))
        check(tok.decode(ids[2:case['answer_indices'][0]-2])==question)
        check(case['alnum_indices']==[i for i,part in zip(case['answer_indices'],chars,strict=True) if any(chr(b).isalnum() for b in part)])
        scores.append(numeric(p,case))
        totals.append([len(ids),len(chars),len(case['alnum_indices'])])
    r=p.paired(a,scores,scores,digest)
    check(r['exact']['neither']==8 and r['metrics']['mean_answer_nll']['mean_abs_delta']==0)
    FOLDER.mkdir(mode=0o700)
    with (FOLDER/'panel.json').open('xb') as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
    check(p.load((FOLDER/'panel.json').read_bytes(),digest)==a)
    print(digest,len(raw),totals,list(map(sum,zip(*totals))))


if __name__=='__main__':main()
