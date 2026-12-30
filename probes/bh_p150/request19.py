"""Frozen synthetic requests only. Copied into .scratch/T440/workload.py at freeze."""
from pathlib import Path
import json,sys,random,shutil
here=Path(__file__).resolve().parent;lab=here.parents[1];stage=lab/'.scratch/T440'
sys.path[:0]=[str(lab),str(lab/'probes/engine_a')]
import client
from suite import payload as standard,blob,sha

def payload(row):
    req=standard(row)
    if row.get('system'):req['messages'].insert(0,dict(role='system',content=row['system']))
    return req

def freeze():
    from probes.ista_panel.panel import _codec
    tok,enc,*_=_codec()
    def encode(row):
        text=enc.encode_messages(payload(row)['messages'],thinking_mode='chat',drop_thinking=True)
        return tok.encode(text,parse_special=True)
    def row(label,n,text):return dict(id=label,split='test',cap=16,seed=440,prompt_n=n,text=text)
    short=row('hi',5,'hi');long=row('long',34122,'')
    rng=random.Random(440);words='red blue green silver apple pear stone river tree wind sky sun book cat music'.split()
    def filler(n):return ''.join(' '+rng.choice(words) for _ in range(n))
    long['system']=filler(4396)
    tail=' Please name the first five colors of the rainbow in order.'
    long['text']=filler(29721-len(tok.encode(tail,parse_special=True)))+tail
    plan={'plans':{},'rows':{}}
    for r in (short,long):
        ids=encode(r);root=ids.index(128803)
        if len(ids)!=r['prompt_n'] or root!=(4398 if r is long else 1) or ids[-2:]!=[128804,128822]:raise ValueError((len(ids),root))
        r['request_sha']=sha(blob(payload(r)));print(r['id'],len(ids),root,ids[-1],r['request_sha'])
        plan['plans'][r['id']]=[r['id']];plan['rows'][r['id']]=r
    with (stage/'requests.json').open('xb') as f:f.write(blob(plan))
    shutil.copyfile(__file__,stage/'workload.py');print('plan',sha(blob(plan)))

if __name__=='__main__':
    if sys.argv[1:]==['freeze']:
        import os
        os.umask(0o077);freeze()
    else:
        mode,index=sys.argv[1:]
        if here!=stage or mode not in ('hi','long') or index!='0' or Path.cwd()!=stage/mode/'0' or not (stage/'permit').is_file():raise RuntimeError('private runner only')
        plan=json.loads((stage/'requests.json').read_bytes());client.suite=lambda:plan;client.order=lambda m:plan['plans'][m];client.payload=payload
        client.main(mode,0)
