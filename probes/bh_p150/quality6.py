"""Pre-inference T390 freeze and parent-side exact marking. Only sandbox6 runs candidate Python."""
import sys,os,random,inspect,json,hashlib,re,collections
from pathlib import Path
here=Path(__file__).resolve().parent; lab=here.parents[1];dst=lab/'.scratch/T390'
sys.path[:0]=[str(here),str(lab),str(lab/'probes/engine_a')]
import coding6,reason6,sandbox6

def mark(text,task):
    if 'cases' in task:return sandbox6.score(text,task)
    final=re.findall(r'^FINAL:[ \t]*(.*)$',text.strip(),re.M)
    if len(final)!=1 or not text.strip().endswith(final[0]):return False
    try:got=json.loads(final[0]);return json.dumps(got,allow_nan=False)==json.dumps(task['answer'])
    except (ValueError,RecursionError):return False

def cases():
    c={f'P{i:02}':dict(t,category='python') for i,t in enumerate(coding6.tasks())}
    c.update({('M' if t['category']=='math' else 'D')+f'{i%14:02}':t for i,t in enumerate(reason6.tasks())});assert len(c)==48
    return c

def test():
    reason6.verify();tasks=cases()
    for name,t in tasks.items():
        if name[0]=='P':
            f=coding6._specs[int(name[1:])][0];s=inspect.getsource(f);s=s[s.index('def '+f.__name__+'('):]
            code='from collections import defaultdict,deque\nfrom functools import lru_cache\nfrom itertools import combinations,product\nfrom copy import deepcopy\nimport json\n'+inspect.getsource(coding6.neighbors)+s+'\nsolve='+f.__name__
            assert mark('```python\n'+code+'\n```',t),name
            assert not mark('```python\ndef solve(*args):return None\n```',t)
        else:
            assert mark('Solution.\nFINAL: '+json.dumps(t['answer']),t) and not mark('FINAL: []',t),name
    print('48 positive and 48 negative controls passed')

def freeze():
    import client
    from probes.ista_panel.panel import _codec
    tok,enc,*_=_codec();rows={};tasks=cases()
    for name,t in tasks.items():
        code=name[0]=='P';text=t['prompt']+'\n\n'+('Explain the approach and important edge cases briefly, then write the complete solution in exactly one fenced ```python code block. Use Python 3.14 standard library only; define solve, no input or printing, no external resources. Each call must return a JSON-compatible value. The function is tested on multiple independent inputs.' if code else 'Work through the problem and show your calculations or reasoning before the answer. Finish with exactly one final line starting FINAL: followed by the requested JSON array of integers on that line. No Markdown on the final line.')
        msg=enc.encode_messages([dict(role='user',content=text)],thinking_mode='chat',drop_thinking=True)
        v=dict(id=name,split='test',text=text,cap=2560 if code else 2048,seed=390,prompt_n=len(tok.encode(msg,parse_special=True)))
        assert v['prompt_n']+v['cap']<=8192 and v['prompt_n']>0
        v['request_sha']=client.sha(client.blob(client.payload(v)));rows[name]=v
    names=list(rows);random.Random(390).shuffle(names);plan=dict(rows=rows,plans={'forward':names,'reverse':names[::-1]})
    os.umask(0o077);dst.mkdir();(dst/'prompts.json').write_bytes(client.blob(plan));(dst/'keys.json').write_text(json.dumps(tasks,allow_nan=False))
    with (dst/'freeze.sha256').open('x') as f:
        for p in [dst/'prompts.json',dst/'keys.json',*sorted(here.glob('*6.py')),lab/'probes/engine_a/client.py']:
            print(hashlib.sha256(p.read_bytes()).hexdigest(),p.relative_to(lab),file=f)
    print('Frozen',client.sha(client.blob(plan)),collections.Counter(t['category'] for t in tasks.values()),max(v['prompt_n'] for v in rows.values()))
if __name__=='__main__':{'test':test,'freeze':freeze}[sys.argv[1]]()
