"""Score completed, blinded answers. Never eval, compile to bytecode, or run model code."""
import ast
import math
import operator
import random
import re
from statistics import median
from suite import CATS, N, SEED, order


class Invalid(ValueError):
    pass


def need(test, why):
    if not test:
        raise Invalid(why)


BINARY = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul,
          ast.FloorDiv:operator.floordiv, ast.Mod:operator.mod}


def expression(text):
    # Restrict both parser input and arithmetic. No attributes, strings, indexing, etc.
    need(0<len(text)<=240 and re.fullmatch(r'[0-9xyminax+*%/(), \t-]+',text),'alphabet')
    root = ast.parse(text,mode='eval').body
    need(sum(1 for _ in ast.walk(root))<=80,'grammar size')

    def parse(n):
        if type(n) is ast.Constant and type(n.value) is int and 0<=n.value<=10000:
            need(ast.get_source_segment(text,n).isdecimal(),'decimal')
            return lambda x,y:n.value
        if type(n) is ast.Name and n.id in ('x','y'):
            return lambda x,y:x if n.id=='x' else y
        if type(n) is ast.UnaryOp and type(n.op) in (ast.UAdd,ast.USub):
            child = parse(n.operand)
            return lambda x,y:child(x,y)*(-1 if type(n.op) is ast.USub else 1)
        if type(n) is ast.BinOp and type(n.op) in BINARY:
            fn, left, right = BINARY[type(n.op)],parse(n.left),parse(n.right)
        elif (type(n) is ast.Call and type(n.func) is ast.Name and n.func.id in ('min','max')
              and len(n.args)==2 and not n.keywords):
            fn = min if n.func.id=='min' else max
            left,right = map(parse,n.args)
        else:
            raise Invalid('grammar')
        return lambda x,y:fn(left(x,y),right(x,y))
    return parse(root)


def reference(k,a,b,x,y):
    # Reference by explicit enumeration where possible rather than the expected syntax.
    if k==0:
        return len(range(0,x+a,y))
    if k==1:
        pos = x%y
        for _ in range(a):
            pos = y-1 if pos==0 else pos-1
        return pos
    if k==2:
        return b*len(range(a,x,y))
    if k==3:
        return -a if x-y < -a else b if x-y > b else x-y
    if k==4:
        return len(set(range(x,x+a)) & set(range(y,y+b)))
    if k==5:
        q,r = divmod(a*x,y)
        return q+int(2*r>=y)
    if k==6:
        return max(a,next(v for v in range(x,x+y) if v%y==0))
    if k==7:
        return next(v for v in range(a,64,y) if v>=x)
    raise Invalid('unknown family')


def grade(case, answer, finish):
    need(case['id'][0] in CATS and finish in ('stop','length') and type(answer) is str,'wrong record')
    if finish=='length':
        return False
    text = answer.strip(' \t\n\r')
    if not case['id'].startswith('C'):
        return text == case['key']
    k = int(case['id'][1]); a,b = case['key']
    try:
        fn = expression(text)
        return all(fn(x,y)==reference(k,a,b,x,y) for x in range(32) for y in range(1,25))
    except (ValueError, SyntaxError, RecursionError, ArithmeticError):
        return False


def check_scores(scores):
    need(set(scores)==set(order('forward')[3:]) and len(scores)==N and
         all(type(x) is bool for x in scores.values()),'incomplete/invalid scores')


def paired(left,right):
    check_scores(left); check_scores(right)
    delta = {k:right[k]-left[k] for k in left}
    return dict(left=sum(left.values()),right=sum(right.values()),wins=sum(d>0 for d in delta.values()),
                losses=sum(d<0 for d in delta.values()),net=sum(delta.values()),
                by_category={c:sum(v for k,v in delta.items() if k[0]==c) for c in CATS})


def sign_tail(values):
    # Exact one-sided sign-flip null over whole template clusters, not repeat rows.
    counts = {0:1}
    for d in values:
        new = {}
        for z,count in counts.items():
            for s in (z-d,z+d):
                new[s]=new.get(s,0)+count
        counts = new
    return sum(n for z,n in counts.items() if z>=sum(values))/sum(counts.values())


def contrast(stock,candidate):
    need(len(stock)==len(candidate)==2,'two matched orders required')
    pairs = [paired(a,b) for a,b in zip(stock,candidate)]
    groups = {c:[sum(b[f'{c}{k}{i}']-a[f'{c}{k}{i}'] for a,b in zip(stock,candidate)
                        for i in range(3)) for k in range(8)] for c in CATS}
    values = sum(groups.values(),[])
    p = sign_tail(values)
    rng = random.Random(SEED)
    boot = sorted(sum(sum(rng.choices(v,k=8)) for v in groups.values()) for _ in range(20000))
    low,high = boot[999],boot[18999]
    passed = (sum(values)>=8 and min(r['net'] for r in pairs)>0 and p<=0.05 and low>0
              and all(sum(v)>=-2 for v in groups.values()))
    return dict(pairs=pairs,delta_pp=sum(values)*100/(2*N),clusters=groups,p_one_sided=p,
                interval90_pp=[x*100/(2*N) for x in (low,high)],quality_pass=passed)


def tails(values):
    need(values and all(0<x<math.inf for x in values),'timings')
    return [median(values),sorted(values)[math.ceil(.95*len(values))-1]]


def serving(runs):
    """Input: two complete validated starts; time in seconds except engine timings in ms."""
    need(len(runs)==2,'need two starts')
    times=[]; latency={k:[] for k in ('short','long','speed')}
    for d,mode in zip(runs,('forward','reverse')):
        need(list(d)==order(mode),'workload order')
        measured=[d[k] for k in ('S1','S2')]
        need(all(r['tokens']==2048 and 0<r['ms']<math.inf for r in measured),'speed streams')
        times.append(sum(r['ms'] for r in measured)/1000)
        for k,r in d.items():
            if k!='S0':
                latency[{'L':'long','S':'speed'}.get(k[0],'short')].append(r['ttft'])
    return dict(warm_tps=8192/sum(times),rates=[4096/t for t in times],ttft={k:tails(v) for k,v in latency.items()})


def stable(scores,runs):
    need(len(scores)==2,'repeat count')
    q=paired(*scores); perf=serving(runs); rates=perf['rates']
    ok=(abs(q['net'])<=5 and q['wins']+q['losses']<=16 and
        max(abs(v) for v in q['by_category'].values())<=4 and min(rates)>=.85*max(rates))
    return dict(stock_pair=q,perf=perf,repeat_pass=ok)


def compare(aa,bb,a_runs,b_runs):
    result=contrast(aa,bb)
    a,b=serving(a_runs),serving(b_runs)
    speed=b['warm_tps']>=max(54,.9*a['warm_tps'])
    latency=all(y<=1.25*x+.35 for k in a['ttft'] for x,y in zip(a['ttft'][k],b['ttft'][k]))
    return dict(quality=result,stock=a,candidate=b,speed_pass=speed,latency_pass=latency,
                metrics_pass=speed and latency and result['quality_pass'])
