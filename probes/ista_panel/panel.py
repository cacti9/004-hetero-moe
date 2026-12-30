"""T222: one explicit build() reads local tokenizer sections. No launch or auto-freeze."""
from pathlib import Path
from itertools import permutations
from collections import deque
import hashlib
import json
import math
import re
import statistics
import types

ROOT = Path(__file__).resolve().parents[2]
T218 = '639a817e37afe97251ef6814dcad04b41bf9dc5565403e9f4426fb5b672e32e3'
T208 = '5fa4d21ba8d19184d9397ff823896b46c3c08acbed99fbde6ef4dfde1e57f0a1'
T199 = 'f2ae092a905152ef6b90a96771b4f2b4bd7f48738af440af3f0f1390ddb811e1'
VOCAB = 129280
ORDER = (4, 1, 7, 2, 6, 3, 8, 5)
A_FIRST = (1, 4, 6, 7)  # one-based pair positions, not case numbers
SCHEDULE = tuple((c, arm) for j,c in enumerate(ORDER,1) for arm in ('AB' if j in A_FIRST else 'BA'))
METRICS = ('mean_answer_nll', 'mean_alnum_nll', 'eos_nll')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def blob(obj):
    return (json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode('ascii')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(path, sha):
    raw = path.read_bytes()
    require(digest(raw)==sha, 'source drift: '+path.name)
    return raw


def _keys():
    # Independent derivations; never execute the prompt as code.
    def fields(xs):
        return ','.join(map(str,xs))
    subtotals = [179+23*n-6*max(0,n-40) for n in (37,62,95)]
    def state(t):
        return (14*3**t+sum(7*j*3**(t-j) for j in range(1,t+1)))%97
    words = [''.join(s) for s in permutations('JKNRT') if s.index('K')<min(s.index('R'),s.index('N'))
             and s.index('T')==s.index('J')+2 and abs(s.index('R')-s.index('N'))>1 and s[0]!='J']
    edges='SA7 SB3 SC8 BA2 BD7 AD3 AE6 CE1 DE2 DF7 EF4'.split()
    def cost(node):
        return 0 if node=='S' else min(cost(a)+int(w) for a,b,w in edges if b==node)
    ring=deque('ABCDEFG')
    def remove():
        ring.rotate(-2)
        return ring.popleft()
    k=''.join(remove() for _ in range(7))
    def best(n):
        nums=[7,9,4,10,3,11,8,6][:n]
        return max(sum(v for j,v in enumerate(nums) if mask>>j&1) for mask in range(1<<n) if not (mask & (mask>>1)))
    access='ABACDBEBCAD'
    def recent(s):
        return ''.join(dict.fromkeys(s[::-1]))[:3]
    hits=sum(x in recent(access[:j]) for j,x in enumerate(access))
    a=5-3; b=a*4; c=8//2; d=b+c
    return (fields((107*n+50)//100 for n in subtotals), fields(map(state,(3,6,9))), fields(sorted(words)),
            fields(map(cost,'ADEF')), fields((k[:3],k[3:6],k[6])), fields(map(best,(3,6,8))),
            fields((hits,len(access)-hits,recent(access)[::-1])), fields((a,b,c,d,d-7)))


def items():
    # Read only the pinned public protocol, not any earlier panel or private plan.
    md=pinned(ROOT/'reports/ista-loss-followup.md',T218).decode('utf-8')
    prefix,=re.findall(r'body: literal `([^`]+)` then',md)
    rows=re.findall(r'^\|([1-8])\|([^|]+)\|`([^`]+)`\|$',md,re.M)
    require([i for i,_,_ in rows]==list('12345678') and tuple(a for _,_,a in rows)==_keys(),'T218 references')
    return [(prefix+' '+q,a) for _,q,a in rows]


def _helper(path,sha):
    path=ROOT/path
    mod=types.ModuleType(path.stem)
    mod.__file__=str(path)
    exec(compile(pinned(path,sha),str(path),'exec'),mod.__dict__)
    return mod


def _codec():
    # Only build() reaches this reader. T199 checks T189 continuity, T049
    # offsets and all five section hashes. It does not run the embedded template.
    prev=_helper('probes/ista_loss_plan/plan.py',T208)
    c=_helper('probes/ista_pilot_codec/codec.py',T199)
    files,index=c.sections()
    t,enc=c.local('tokenizer'),c.local('encoder')
    cfg,vocab,tt=(json.loads(files[n]) for n in ('tokenizer.json','vocab.json','token_type.json'))
    merges=files['merges.txt'].decode().replace('\r\n','\n').split('\n')
    require(cfg['pre']=='joyai-llm' and cfg['model']=='gpt2' and t.JOYAI_PATTERNS==cfg['pre_patterns'] and
            len(vocab)==len(tt)==cfg['vocab_size']==VOCAB and set(vocab.values())==set(range(VOCAB)) and
            len(merges)==cfg['n_merges']==127741 and not cfg['add_bos_token'] and
            cfg['special_ids']['tokenizer.ggml.eos_token_id']==1 and cfg['special_ids']['tokenizer.ggml.bos_token_id']==0,
            'codec geometry')
    tok=t.Tokenizer(sorted(vocab,key=vocab.get),merges,tt,pre=cfg['pre'])
    return tok,enc,prev.ascii_split,lambda pieces:c.oracle(pieces,vocab,merges),digest(blob(index))


def build():
    questions=items()
    tok,enc,split,oracle,source=_codec()
    markers=[enc.bos_token,enc.USER_SP_TOKEN,enc.ASSISTANT_SP_TOKEN,enc.thinking_end_token,enc.eos_token]
    controls=[tok.ids[s] for s in markers]
    bos,user,assistant,close,eos=controls
    require(bos==0 and eos==1 and len(set(controls))==5 and all(tok.encode(s,parse_special=True)==[i]
            and tok.token_types[i] in (3,4) for s,i in zip(markers,controls,strict=True)), 'controls')
    pieces,plain,panel=[],[],[]
    for number,(question,answer) in enumerate(questions,1):
        parts=[]
        for text in (question,answer):
            p=split(text)
            require(tok._split(text)==p,'segmentation')
            span=tok.encode(text,parse_special=True)
            require(span and all(tok.token_types[i]==1 for i in span) and tok.decode(span,errors='strict')==text,'normal span')
            pieces.extend(p); plain.extend(span); parts.append(span)
        q,a=parts
        rendered=enc.encode_messages([dict(role='user',content=question),dict(role='assistant',content=answer)],
                                     thinking_mode='chat',drop_thinking=True)
        ids=tok.encode(rendered,parse_special=True)
        require(ids==[bos,user,*q,assistant,close,*a,eos] and tok.decode(ids,errors='strict')==rendered,'delimiters')
        target=list(range(len(q)+4,len(ids)-1))
        alnum=[i for i in target if re.search(rb'[a-zA-Z0-9]',tok.token_bytes(ids[i]))]
        case=dict(version='t222-v1',case=number,vocab=VOCAB,ids=ids,eos=eos,eos_indices=[len(ids)-1],
                  answer_indices=target,alnum_indices=alnum,controls=controls.copy(),tokenizer_sha256=source,
                  t199_sha256=T199,t208_sha256=T208,t218_sha256=T218,item_sha256=digest(blob([question,answer])))
        _check(case,number)
        panel.append(case)
    require(oracle(pieces)==plain,'BPE oracle')
    return panel


def _ints(xs):
    return type(xs) is list and all(type(i) is int for i in xs)


def _check(c,number):
    require(type(c) is dict and set(c)=={'case','version','vocab','ids','eos','eos_indices','answer_indices',
            'alnum_indices','controls','tokenizer_sha256','t199_sha256','t208_sha256','t218_sha256','item_sha256'},'schema')
    require(c['version']=='t222-v1' and type(c['case']) is int and c['case']==number and 1<=number<=8 and
            c['vocab']==VOCAB and type(c['vocab']) is int and type(c['eos']) is int and c['eos']==1 and
            (c['t199_sha256'],c['t208_sha256'],c['t218_sha256'])==(T199,T208,T218) and
            all(type(c[k]) is str and re.fullmatch('[0-9a-f]{64}',c[k]) for k in ('tokenizer_sha256','item_sha256')),'case pin')
    ids,a,m,ctrl=(c[k] for k in ('ids','answer_indices','alnum_indices','controls'))
    require(all(_ints(xs) for xs in (ids,a,m,ctrl,c['eos_indices'])) and 7<=len(ids)<=512 and
            all(0<=i<VOCAB for i in ids) and len(ctrl)==len(set(ctrl))==5 and ctrl[0]==0 and ctrl[-1]==1 and
            [i for i in ids if i in ctrl]==ctrl and ids[:2]==ctrl[:2] and ids[-1]==1 and
            c['eos_indices']==[len(ids)-1] and a and 5<=a[0]<len(ids)-1 and ids[a[0]-2:a[0]]==ctrl[2:4] and
            a==list(range(a[0],len(ids)-1)) and m and sorted(set(m))==m and set(m)<=set(a),'masks')


def verify(panel, expected_sha256):
    """Validate an already parsed panel against a separately trusted canonical SHA-256."""
    require(type(panel) is list and len(panel)==8 and digest(blob(panel))==expected_sha256,'panel pin')
    for j,(c,item) in enumerate(zip(panel,items(),strict=True),1):
        _check(c,j)
        require(c['item_sha256']==digest(blob(item)) and c['controls']==panel[0]['controls'] and
                c['tokenizer_sha256']==panel[0]['tokenizer_sha256'],'item binding')
    require(len({tuple(c['ids']) for c in panel})==8,'duplicate sequence')
    return panel


def load(raw,expected_sha256):
    require(type(raw) is bytes and 0<len(raw)<=131072 and digest(raw)==expected_sha256,'file pin')
    panel=json.loads(raw)
    require(raw==blob(panel),'noncanonical file')
    return verify(panel,expected_sha256)


def score(case,logits):
    """Use a case from verify/load. Parent separately validates all T209 rows and child evidence."""
    import numpy as np
    _check(case,case.get('case') if type(case) is dict else None)
    ids=case['ids']; a=case['answer_indices']; m=case['alnum_indices']; end=case['eos_indices'][0]
    require(type(logits) in (np.ndarray,np.memmap) and logits.dtype==np.float32 and logits.shape==(len(ids),VOCAB),'logits')
    nll={}; first=None
    for j,i in enumerate(a+[end]):
        row=np.asarray(logits[i-1],dtype=np.float64)
        require(np.isfinite(row).all(),'nonfinite predictor')
        top=int(row.argmax())
        if first is None and top!=ids[i]:
            first='eos' if i==end else j
        high=float(row[top]); gap=high-float(row[ids[i]])
        row-=high
        with np.errstate(under='ignore'):
            np.exp(row,out=row)
        nll[i]=gap+math.log(float(row.sum(dtype=np.float64)))
    return dict(case=case['case'],case_sha256=digest(blob(case)),answer_tokens=len(a),alnum_tokens=len(m),
                mean_answer_nll=math.fsum(nll[i] for i in a)/len(a),mean_alnum_nll=math.fsum(nll[i] for i in m)/len(m),
                eos_nll=nll[end],exact=first is None,first_mismatch=first)


def paired(panel,a,b,expected_sha256):
    """a and b are complete score sequences in case-number order, NOT launch order."""
    verify(panel,expected_sha256)
    require(all(type(arm) in (tuple,list) and len(arm)==8 for arm in (a,b)),'pair coverage')
    counts=dict(both=0,a_only=0,b_only=0,neither=0)
    for j,(c,x,y) in enumerate(zip(panel,a,b,strict=True),1):
        for r in (x,y):
            require(type(r) is dict and set(r)=={'case','case_sha256','answer_tokens','alnum_tokens','exact','first_mismatch',*METRICS}
                    and all(type(r[k]) is int for k in ('case','answer_tokens','alnum_tokens')) and r['case']==j and
                    r['case_sha256']==digest(blob(c)) and r['answer_tokens']==len(c['answer_indices']) and
                    r['alnum_tokens']==len(c['alnum_indices']) and all(type(r[k]) is float and math.isfinite(r[k]) and r[k]>=0 for k in METRICS),'paired score')
            miss=r['first_mismatch']
            require((miss is None or miss=='eos' or type(miss) is int and 0<=miss<r['answer_tokens']) and
                    r['exact'] is (miss is None),'exactness')
        counts[['neither','a_only','b_only','both'][int(x['exact'])+2*int(y['exact'])]]+=1
    metrics={}
    for k in METRICS:
        delta=[y[k]-x[k] for x,y in zip(a,b,strict=True)]
        metrics[k]=dict(a=statistics.fmean(x[k] for x in a),b=statistics.fmean(y[k] for y in b),
                        deltas=delta,mean_delta=statistics.fmean(delta),mean_abs_delta=statistics.fmean(map(abs,delta)),
                        sample_sd=statistics.stdev(delta),max_abs_delta=max(map(abs,delta)),
                        stock_order_means={arm:statistics.fmean(delta[i-1] for i,s in SCHEDULE[::2] if s==arm) for arm in 'AB'})
    return dict(panel_sha256=expected_sha256,unit='nats',contrast='B-A',primary='mean_answer_nll',metrics=metrics,
                exact=dict(**counts,a=counts['both']+counts['a_only'],b=counts['both']+counts['b_only']),
                cases=[dict(case=x['case'],a=x.copy(),b=y.copy()) for x,y in zip(a,b,strict=True)])
