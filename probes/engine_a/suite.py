"""T363: deterministic single-turn work. No inference; no generated code execution."""
import hashlib
import json
import random
from itertools import permutations
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
CATS = 'CRIL'  # coding, reasoning, instruction, long retrieval
SEED = 3631214
N = 96
CAP = 96


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode('ascii')


def coding(k, rng, i):
    a = 3 + ((3*k + 5*i) % 8)
    b = rng.randrange(2, 8)
    specs = [
        f'Pack x records plus {a} header records into pages of y records. Return the number of pages required.',
        f'A circular buffer of size y has cursor x % y. Return its new zero-based index after backing up {a} positions.',
        f'The first {a} minutes are free. Bill each started block of y minutes after that at {b} cents. Return the bill for x minutes.',
        f'Clip the signed error x-y to the inclusive range [-{a}, {b}].',
        f'Return how many integers belong to both half-open ranges [x,x+{a}) and [y,y+{b}).',
        f'Return the nearest integer to {a} times x divided by y, rounding exact ties upward.',
        f'Round x up to the next multiple of y (keep x if divisible), but never return less than {a}.',
        f'A train leaves at time {a}, then every y minutes. Return the earliest departure time at or after minute x.',
    ]
    return (specs[k] + ' Write the return expression in Python for integers 0<=x<=31 and 1<=y<=24. '
            'Use only x, y, decimal integers 0..10000, + - * // % parentheses and two-argument min or max. '
            'Output one expression only, no return keyword, comments or Markdown.'), [a,b]


def reasoning(k, rng, i):
    a,b,c,d,e,f,g,h = rng.sample(range(2,16),8)
    if k == 0:
        q = f'A job billed at {a} cents per minute has a fixed fee of {c} cents. After {b} minutes the rate drops to {d} cents per minute. How many cents for {b+e} minutes?'
        ans = c+a*b+d*e
    elif k == 1:
        q = f'At noon three bells ring together. They ring every {a}, {b} and {c} minutes respectively. How many minutes later do they first all ring together?'
        ans = next(t for t in range(1,a*b*c+1) if not (t%a or t%b or t%c))
    elif k == 2:
        weights = [a,b,c,d,e,f]
        q = f'These crates in a line have weights {weights}. What maximum weight can you take if you cannot take adjacent crates?'
        ans = max(sum(v for j,v in enumerate(weights) if m>>j&1) for m in range(64) if not m&(m>>1))
    elif k == 3:
        p,r,s,t,u = rng.sample('ABCDE',5)
        q = f'How many orders of the five distinct letters ABCDE have {p} before {r}, {s} immediately before {t}, and {u} not first?'
        ans = sum(z.index(p)<z.index(r) and z.index(s)+1==z.index(t) and z[0]!=u for z in permutations('ABCDE'))
    elif k == 4:
        q = f'Only these directed edges exist: SA:{a} SB:{b} AB:{c} AC:{d} BC:{e} BD:{f} CT:{g} DT:{h}. SA means S to A. What is the cheapest cost from S to T?'
        ans = min(a+d+g, a+c+e+g, a+c+f+h, b+e+g, b+f+h)
    elif k == 5:
        q = f'In a best-of-{2*a-1} tournament each win is worth {d} dollars, each loss costs {b}. I win the tournament with exactly {c%a} losses. What is my net dollar gain (possibly negative)?'
        ans = d*a-b*(c%a)
    elif k == 6:
        # Require recall in addition to arithmetic; fixed, unambiguous element references.
        elements = [('carbon',6),('iodine',53),('silver',47),('copper',29),('titanium',22),('xenon',54),('calcium',20),('oxygen',8)]
        (name,x),(other,y) = elements[2*i:2*i+2]
        q = f'How many protons in total are in {a} atoms of {name} and {b} atoms of {other}?'
        ans = a*x+b*y
    else:
        q = f'How many integers from 1 through {a*100+b} inclusive are divisible by {c} or {d} but not both?'
        ans = sum((v%c==0) != (v%d==0) for v in range(1,a*100+b+1))
    return q+' Give just the answer as a single base-10 integer without grouping, leading zeros or explanation.', str(ans)


def instruction(k, rng, i):
    words = rng.sample('fern elm otter wind lake road clay wave brick lime frog rose bear wolf star moon oak pine'.split(),8)
    nums = rng.sample(range(11,90),8)
    pairs = list(zip(words,nums))
    data = ' '.join(f'{w}={n}' for w,n in pairs)
    if k == 0:
        q = 'Take the three keys with highest values, sorted by decreasing value. Uppercase and join with one colon.'
        ans = ':'.join(w.upper() for w,n in sorted(pairs,key=lambda p:-p[1])[:3])
    elif k == 1:
        q = 'Sort by key alphabetically. Return just the values at positions 2, 4 and 6 (one-based) joined by a slash.'
        ans = '/'.join(str(n) for w,n in sorted(pairs)[1:6:2])
    elif k == 2:
        q = 'Keep the first five pairs, reverse their order, replace = by : and separate pairs with a single comma.'
        ans = ','.join(f'{w}:{n}' for w,n in reversed(pairs[:5]))
    elif k == 3:
        q = 'Use pairs 1,3,5,7 in that order (one-based). For each, concatenate the last letter of the key and the first digit of the value. Join those codes without separators.'
        ans = ''.join(w[-1]+str(n)[0] for w,n in pairs[::2])
    elif k == 4:
        q = 'Sort all values as numbers. Return the two middle values, larger first, in square brackets separated by a semicolon.'
        ans = '[%s;%s]' % tuple(sorted(nums)[4:2:-1])
    elif k == 5:
        q = 'Write all the keys in reverse alphabetical order, separated by a single plus. Capitalize only the first letter of each key.'
        ans = '+'.join(w.title() for w in sorted(words,reverse=True))
    elif k == 6:
        q = 'Keep exactly the keys with four letters, in input order. Reverse each key and join the results with a hyphen.'
        ans = '-'.join(w[::-1] for w in words if len(w)==4) or 'NONE'
        q += ' If none qualify, return NONE.'
    else:
        q = 'List the two lowest-value keys (cheapest first), then the highest-value key. Append the number of letters directly to each key. Use | as separator.'
        z = sorted(pairs,key=lambda p:p[1]); ans = '|'.join(w+str(len(w)) for w,n in [z[0],z[1],z[-1]])
    return f'{data}\n{q} Return only that string without spaces or Markdown.', ans


def retrieval(k, rng, i):
    # Independent catalog per case, no implicit sorting. Each column except bay is unique.
    n = 248
    keys = rng.sample(range(100,1000),n)
    serial = rng.sample(range(10000,99999),n)
    bays = rng.choices('01234567',k=n)
    refs = rng.sample(keys,n)
    rows = list(zip(keys,bays,serial,refs))
    table = '\n'.join(f'{u},{b},{s},{r}' for u,b,s,r in rows)
    a,b,c = [rng.randrange(j,j+65) for j in (2,92,181)]
    a,b,c = (a,b,c)[i%3:] + (a,b,c)[:i%3]
    if k == 0:
        q = f'Return the serial of ID {keys[a]}.'
        vals = [serial[a]]
    elif k == 1:
        q = f'Which ID has serial {serial[a]}?'
        vals = [keys[a]]
    elif k == 2:
        q = f'Return serials for IDs {keys[b]}, {keys[a]}, {keys[c]}, in that order.'
        vals = [serial[j] for j in (b,a,c)]
    elif k == 3:
        q = f'Find ID {keys[a]}. Treat its ref as an ID and return the referenced row\'s serial (one hop only).'
        vals = [serial[keys.index(refs[a])]]
    elif k == 4:
        q = f'Return the ref in the row immediately below ID {keys[a]}, then the ref immediately above it.'
        vals = [refs[a+1],refs[a-1]]
    elif k == 5:
        q = f'Find the row whose ref is {keys[a]}. Return its ID, then its bay.'
        j = refs.index(keys[a]); vals = [keys[j],bays[j]]
    elif k == 6:
        q = f'Return the IDs of the first and last rows in bay {bays[a]}, in file order.'
        hits = [u for u,zone,s,r in rows if zone==bays[a]]; vals = [hits[0],hits[-1]]
    else:
        q = f'Look up IDs {keys[a]} and {keys[b]}. Which has the larger serial? Return just that ID.'
        vals = [keys[max((a,b),key=serial.__getitem__)]]
    return f'Warehouse catalog CSV in file order:\nID,bay,serial,ref\n{table}\n{q} Output only the requested digits, separating multiple fields by commas without spaces.', ','.join(map(str,vals))


def questions():
    out = {}
    for cat,make in zip(CATS,(coding,reasoning,instruction,retrieval),strict=True):
        for k in range(8):
            for i in range(4):
                name = f'{cat}{k}{i}'
                rng = random.Random(f'{SEED}/{name}')
                q,key = make(k,rng,i)
                out[name] = dict(id=name, text=q, key=key, cap=CAP, seed=SEED+len(out), split='dev' if i==3 else 'test')
    return out


def speed():
    # T195 first two prompts; third adds a distinct measured long coding request.
    subjects = ['LRU cache project: implement a thread-safe weighted TTL cache with single-flight loading, eviction callbacks and persistence.',
                'Queue project: implement a thread-safe persistent priority task queue with retries, leases, delayed scheduling and dead letters.',
                'Scheduler project: implement a dependency graph job executor with worker threads, cancellation, priorities and status queries.']
    task = (' Write the complete Python 3 module with extensive documentation, type annotations, validation, debug statistics and an example CLI.'
            ' Include at least 45 complete runnable unittest cases, with concurrency tests, property checks and detailed docstrings.'
            ' Use only the standard library. Return one full Python source file starting with imports; no markdown and no prose outside code.'
            ' Include all tests in full, not abridged or templated.')
    return {f'S{i}':dict(id=f'S{i}',text=s+task,seed=SEED-1-i,cap=2048 if i else 512,split='speed') for i,s in enumerate(subjects)}


def order(mode):
    # Never send all development items; one disjoint example per format in smoke.
    if mode=='dev':
        return ['S0','C13','R23','I43','L33']
    if mode not in ('forward','reverse'):
        raise ValueError('unknown order')
    ids = [f'{c}{k}{i}' for c in CATS for k in range(8) for i in range(3)]
    random.Random(SEED).shuffle(ids)
    return ['S0','S1','S2'] + (ids if mode=='forward' else ids[::-1])


def payload(row):
    return dict(model='basalt', messages=[dict(role='user',content=row['text'])], n=1, stream=True,
                stream_options={'include_usage':True},temperature=0,top_p=1.0,seed=row['seed'],
                chat_template_kwargs={'enable_thinking':False}, max_tokens=row['cap'])


def build():
    import sys
    sys.path.insert(0,str(LAB))
    from probes.ista_panel.panel import _codec
    tok,enc,_,_,src = _codec()
    rows = questions() | speed()
    for v in rows.values():
        body = payload(v)
        text = enc.encode_messages(body['messages'],thinking_mode='chat',drop_thinking=True)
        tokens = tok.encode(text,parse_special=True)
        if (not v['text'].isascii() or tok.decode(tokens,errors='strict')!=text or
                len(tokens)+v['cap']>8192 or (v['id'][0]=='L' and len(tokens)<2048)):
            raise ValueError(('prompt bounds',v['id'],len(tokens)))
        v.update(prompt_n=len(tokens),request_sha=sha(blob(body)))
    if len({v['text'] for v in rows.values()}) != len(rows):
        raise ValueError('duplicate task texts')
    return dict(version='engine-a/v1',tokenizer=src,rows=rows,plans={m:order(m) for m in ('dev','forward','reverse')})


if __name__=='__main__':
    import sys
    obj = build()
    for c in CATS+'S':
        sizes = [v['prompt_n'] for k,v in obj['rows'].items() if k[0]==c]
        print(c,len(sizes),min(sizes),max(sizes))
    print('suite',sha(blob(obj)))
    if sys.argv[1:]==['--freeze']:
        dest = LAB/'.scratch/T363'
        dest.mkdir(mode=0o700)
        with (dest/'suite.json').open('xb') as f:
            f.write(blob(obj))
