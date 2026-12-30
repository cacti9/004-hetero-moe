"""T221: T218 published text only. No tokenizer, fixtures, eval or external modules."""
from fractions import Fraction
from hashlib import sha256
from itertools import permutations, combinations
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
PREFIX = 'Relay-218. Reply with the requested fields only, joined by commas, no spaces.'

def check(ok, why):
    if not ok:
        raise ValueError(why)

def answers():
    # Charge each unit independently. Positive nearest, half up, exact rational cents.
    def total(n):
        base = 179 + sum(23 if unit <= 40 else 17 for unit in range(1,n+1))
        return int(Fraction(107*base,100) + Fraction(1,2))
    yield [total(n) for n in (37,62,95)]
    # Closed form before taking the residue.
    yield [(14*3**n + 7*sum(t*3**(n-t) for t in range(1,n+1)))%97 for n in (3,6,9)]
    # J must be second or third; assign all remaining letters to the free positions.
    words = []
    for j in [1,2]:
        for rest in permutations('KNR'):
            it = iter(rest)
            w = ''.join('J' if i==j else 'T' if i==j+2 else next(it) for i in range(5))
            if w.index('K') < min(w.index('R'),w.index('N')) and 'RN' not in w and 'NR' not in w:
                words.append(w)
    yield sorted(words)
    # Enumerate all paths in this acyclic graph instead of relaxing edges.
    graph = {'S':{'A':7,'B':3,'C':8},'B':{'A':2,'D':7},'A':{'D':3,'E':6},
             'C':{'E':1},'D':{'E':2,'F':7},'E':{'F':4}}
    def costs(start,end):
        if start == end:
            yield 0
        for v,d in graph.get(start,{}).items():
            for x in costs(v,end):
                yield x+d
    yield [min(costs('S',v)) for v in 'ADEF']
    # Visit fixed seats clockwise, skipping removed people.
    removed = ''
    i = count = 0
    while len(removed)<6:
        person = 'ABCDEFG'[i%7]
        i += 1
        if person not in removed:
            count += 1
            if count%3 == 0:
                removed += person
    yield [removed[:3],removed[3:],next(x for x in 'ABCDEFG' if x not in removed)]
    # b is the best sum over non-adjacent positions of the current prefix.
    xs = [7,9,4,10,3,11,8,6]
    yield [max(sum(xs[i] for i in c) for k in range(n+1) for c in combinations(range(n),k)
               if all(j-i>1 for i,j in zip(c,c[1:]))) for n in (3,6,8)]
    # Stack distance via last occurrence; simulate no cache evictions.
    s = 'ABACDBEBCAD'
    hits = [i+1 for i,c in enumerate(s) if c in s[:i] and len(set(s[s.rfind(c,0,i)+1:i])) < 3]
    check(hits==[3,8], 'hit positions')
    yield [len(hits), len(s)-len(hits), ''.join(sorted(set(s),key=s.rindex)[-3:])]
    # Postorder intermediate values of the expression tree.
    a = 5-3
    b = a*4
    c = 8//2
    yield [a,b,c,b+c,b+c-7]

def kind(c):
    return 's' if c==' ' else 'd' if c.isdigit() else 'l' if c.isalpha() else 'p'

def scan(s):
    check(s.isascii() and s.isprintable() and s.strip()==s and '  ' not in s,'body')
    i=0
    while i<len(s):
        j=i+1
        k=kind(s[i])
        after=kind(s[j]) if j<len(s) else None
        if k=='p' and after=='l' or k=='s' and after in ('p','l'):
            k=after
        while j<len(s) and kind(s[j])==k and (k!='d' or j-i<3):
            j+=1
        yield s[i:j]
        i=j

def t208(s):
    # Literal transcription of plan.py:61-65, without importing it or loading any plans.
    p=r'[!-/:-@\[-`{-~]'
    pattern=p+r'[A-Za-z]+| ?[A-Za-z]+| ?'+p+r'+| +'
    return [piece for part in re.split('([0-9]{1,3})',s)
            for piece in ([part] if part.isdigit() else re.findall(pattern,part))]

def main():
    raw = (ROOT/'reports/ista-loss-followup.md').read_bytes()
    check(sha256(raw).hexdigest()=='639a817e37afe97251ef6814dcad04b41bf9dc5565403e9f4426fb5b672e32e3','T218 version')
    text = raw.decode()
    check(text.count('literal `'+PREFIX+'` then **one ASCII space**')==1,'prefix')
    rows = re.findall(r'^\|([1-8])\|([^|\n]+)\|`([^|`\n]+)`\|$',text,re.M)
    check([n for n,_,_ in rows]==list('12345678'),'row order')
    for (n,q,a),parts in zip(rows,answers(),strict=True):
        check(a==','.join(map(str,parts)) and re.fullmatch('[A-Z0-9]+(?:,[A-Z0-9]+)+',a),'answer '+n)
        user=PREFIX+' '+q
        for body in user,a:
            pieces=list(scan(body))
            check(''.join(pieces)==body and pieces==t208(body),'split '+n)
        cap=len(user)+len(a)+5
        check(cap<=512,'conditional byte bound')
        print(n,a,'user/answer bytes',len(user),len(a),'max IDs',cap,'answer pieces',pieces)
    print('PASS 8 keys; 16 spans; no token IDs measured')

if __name__=='__main__':
    main()
