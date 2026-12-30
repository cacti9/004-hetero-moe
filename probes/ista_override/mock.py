"""Synthetic quality-only target override. No model inputs or device dependencies."""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from math import exp, frexp, isfinite
from random import Random
from struct import pack
from types import MappingProxyType

D, K = 32, 6
SELECTED = ((0, 0), (0, 4), (1, 2))  # fixed before generating any rows
ROLES = ('gate', 'up', 'down')
ARMS = ('stock', 'I', 'F', 'MSE')
PATHS = ('main', 'ram', 'refill', 'mapped', 'cpu', 'fallback')
PHASES = ('prompt-step', 'prompt-chunk', 'target', 'verify', 'draft')
LEVELS = (0., .5, 1., 1.5, 2., 3., 4., 6.)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return sha256(data).hexdigest()


def decode(nibble, scale):
    require(0 <= scale < 255 and 0 <= nibble < 16, 'FP4 data')
    return (-1 if nibble & 8 else 1) * LEVELS[nibble & 7] * 2.**(scale-127)


def mse(group):
    """T142 numeric KN rule, no gain; no emulation of page packing."""
    peak = max(map(abs, group))
    if not peak:
        return group
    exponent = frexp(peak)[1] - 1
    def quant(step):
        return tuple(max(-7, min(7, round(x/step))) * step for x in group)
    return min((quant(2.**(exponent+i)) for i in (-4,-3,-2,-1)),
               key=lambda y: sum((a-b)**2 for a,b in zip(group,y)))


@lru_cache(None)
def matrix(layer, expert, role, kind):
    # Generate a toy official-format source [N,K], one scale per 32 K.
    if kind == 'MSE':
        src = matrix(layer,expert,role,'F')
        return tuple(mse(row[:16])+mse(row[16:]) for row in src)
    rng = Random(10000*layer + 10*expert + ROLES.index(role) + (kind=='D')*100000)
    columns = []
    for _ in range(D):
        scale = rng.randrange(121,125)
        pairs = rng.randbytes(D//2)
        col = tuple(decode((b >> shift)&15, scale) for b in pairs for shift in (0,4))
        if kind in ('I','D'):
            # Synthetic decoded IQ proxy (or independent draft); not an IQ codec.
            col = tuple((1 if x>.0625 else -1 if x<-.0625 else 0)*.1875 for x in col)
        columns.append(col)
    return tuple(zip(*columns))


@dataclass(frozen=True)
class Bundle:
    key: tuple
    projections: tuple

    def digest(self):
        h = sha256(repr((self.key, ROLES, D, 'KN')).encode())
        require(len(self.projections)==3, 'projection count')
        for m in self.projections:
            require(len(m)==D and all(len(r)==D for r in m), 'geometry')
            for row in m:
                h.update(pack('<32d', *row))
        return h.hexdigest()


@lru_cache(None)
def source(layer, expert, kind):
    return Bundle((layer,expert,kind),tuple(matrix(layer,expert,r,kind) for r in ROLES))


def q8(x):
    unit = max(map(abs,x))/127 or 1
    return tuple(round(v/unit)*unit for v in x)


def dot(x, w):
    return tuple(sum(a*b for a,b in zip(x,col)) for col in zip(*w))


def evaluate(bundle, x, reference):
    gate, up, down = bundle.projections
    x = x if reference else q8(x)
    def activate(g,u):
        g = min(g,10.)
        return g / (1+exp(-g)) * max(-10.,min(10.,u))
    h = tuple(map(activate,dot(x,gate),dot(x,up)))
    return dot(h if reference else q8(h),down)


@dataclass(frozen=True)
class Receipt:
    ticket: tuple
    digest: str
    output: tuple


class Session:
    def __init__(self, arm, epoch=1):
        require(arm in ARMS, 'arm')
        self.arm = arm
        self.pins = MappingProxyType({k:source(*k,arm).digest() for k in SELECTED} if arm!='stock' else {})
        # Independent providers may fail. Neither establishes expected identity.
        self.sidecar = {k:source(*k,arm) for k in self.pins}
        self.recovery = self.sidecar.copy()
        self.identity = self.manifest()
        self.epoch = epoch
        self.cache = {}
        self.history = []
        self.failed = False
        self.seq = 0

    def manifest(self):
        return sha(repr(('toy-v1',self.arm,SELECTED,tuple(self.pins.items()),'scalar64')).encode())

    def bundle(self, key, path):
        # A cold miss or host fallback may not resolve through the stock pack.
        if path in ('mapped','refill','fallback'):
            self.cache.pop(key,None)
        if path=='fallback':
            b = self.recovery.get(key)
        else:
            if key not in self.cache:
                self.cache[key] = self.sidecar.get(key)
            b = self.cache[key]
        require(isinstance(b,Bundle) and b.key==(*key,self.arm) and b.digest()==self.pins[key], 'bundle mismatch')
        return b

    def run(self, phase, layer, rows, paths, fault=None):
        require(not self.failed, 'poisoned')
        self.seq += 1
        try:
            return self._visit(phase,layer,rows,paths,fault)
        except Exception:
            self.failed = True
            raise

    def _visit(self, phase, layer, rows, paths, fault):
        require(self.identity==self.manifest(), 'manifest drift')
        require(phase in PHASES and layer in (0,1), 'scope')
        require(len(rows)==1 if phase=='target' else 1<=len(rows)<=(256 if phase=='prompt-chunk' else 8), 'width')
        stock, selected, trace = {}, {}, []
        for t,(x,top,shared) in enumerate(rows):
            require(len(x)==len(shared)==D and all(isfinite(v) for v in (*x,*shared)), 'row')
            require(len(top)==K and len({e for e,w in top})==K, 'routes')
            for k,(e,w) in enumerate(top):
                require(type(e) is int and 0<=e<384 and isfinite(w), 'pair')
                path = paths[e]
                require(path in PATHS, 'path')
                r = t*K+k
                key = layer,e
                stock[r] = evaluate(source(*key,'D' if phase=='draft' else 'I'),x,False)
                if phase!='draft' and key in self.pins:
                    selected.setdefault(key,[]).append((r,x))
        # Model private host rows replacing stock pointers before the one sum.
        private = {}
        for key,group in reversed(tuple(selected.items())):
            b = self.bundle(key, paths[key[1]])
            for r,x in reversed(group):
                ticket = self.identity,self.epoch,self.seq,phase,key,r
                res = Receipt(ticket,b.digest(),evaluate(b,x,True))
                if fault:
                    res = fault(res)
                require(res is not None and res.ticket==ticket and res.digest==self.pins[key], 'bad completion')
                require(r not in private and len(res.output)==D and all(map(isfinite,res.output)), 'bad output')
                private[r] = res.output
                trace.append((phase,key,r,paths[key[1]],res.digest))
        expected = {K*t+k for t,(_,top,_) in enumerate(rows) for k,(e,_) in enumerate(top)
                    if phase!='draft' and (layer,e) in self.pins}
        require(set(private)==expected, 'scatter')
        out = []
        for t,(_,top,shared) in enumerate(rows):
            acc = [0.]*D
            for k,(_,w) in enumerate(top):
                r = t*K+k
                y = private.get(r,stock[r])
                acc = [a+w*v for a,v in zip(acc,y)]
            out.append(tuple(a+b for a,b in zip(acc,shared)))
        self.history.extend(trace)
        return tuple(out)
