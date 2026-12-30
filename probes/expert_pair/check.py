"""T095 offline model: page ownership, byte accounting and host layout. No TT calls."""
from collections import Counter
from dataclasses import dataclass, replace
from itertools import product
from struct import pack, unpack


WIDTH = 5120
PAGE = 512
N = dict(g=72, u=72, h=72, d=160)
K = dict(g=160, u=160, d=72)


def require(cond, why):
    if not cond:
        raise ValueError(why)


@dataclass(frozen=True)
class Task:
    wave: int
    core: int
    expert: int
    op: str
    n: int
    a: str
    b: str
    dst: str
    kt: int
    nt: int


def plan(mixed):
    jobs = []
    for e in range(2):
        for op, nmax in N.items():
            for n in range(nmax):
                if op in 'gu':
                    w, c = divmod((2*e + int(op == 'u'))*72 + n, 110)
                    a, b = 'X', op.upper()+str(e)
                elif op == 'h':
                    i = e*72+n
                    if mixed:
                        w, c = divmod(i+68, 110)
                        w += 2
                    else:
                        w, c = divmod(i, 110)
                        w += 3
                    a, b = 'g'+str(e), 'u'+str(e)
                else:
                    w, c = divmod(e*160+n, 110)
                    w += 4 if mixed else 5
                    a, b = 'h'+str(e), 'D'+str(e)
                jobs.append(Task(w, c, e, op, n, a, b, op+str(e), K.get(op, 0), nmax))
    return sorted(jobs, key=lambda t: (t.wave, t.core))


def reads(t):
    if t.op == 'h':
        yield [(t.a, t.n, t.b, t.n)]
    for start in range(0, t.kt, 8):
        yield [(t.a, k, t.b, k*t.nt+t.n) for k in range(start, start+8)]


def verify(jobs, reader=reads):
    cores, writers, weights = set(), {}, set()
    dram = zero = 0
    for t in jobs:
        e, p, n = str(t.expert), t.op, t.n
        require(e in ('0', '1') and p in N and 0 <= n < N[p], 'bounds')
        require(0 <= t.core < 110 and t.wave >= 0 and (t.wave,t.core) not in cores, 'core')
        cores.add((t.wave,t.core))
        dst = (t.dst,n)
        require(t.dst == p+e and dst not in writers, 'writer')
        writers[dst] = t.wave
        if p == 'h':
            require(list(reader(t)) == [[('g'+e,n,'u'+e,n)]], 'bridge inputs')
            require(all(writers.get((s+e,n),99) < t.wave for s in 'gu'), 'bridge dependency')
            dram += 3*PAGE
            zero += 2*6*256
        else:
            k = 0
            for block in reader(t):
                require(len(block) == 8, 'group')
                for a, x, b, y in block:
                    require(x == k and a == ('h'+e if p == 'd' else 'X'), 'activation order')
                    if p == 'd':
                        require(writers.get((a,x),99) < t.wave, 'hidden dependency')
                    require(b == p.upper()+e and divmod(y,N[p]) == (k,n), 'weight page')
                    require((b,y) not in weights, 'duplicate weight')
                    weights.add((b,y))
                    k += 1
            require(k == K[p], 'K length')
            dram += k*(PAGE+320)+PAGE
    require(set(writers) == {(p+e,n) for e in '01' for p in N for n in range(N[p])}, 'coverage')
    require((len(weights),dram,zero) == (69120,58040320,442368), 'budget')
    return list(Counter(t.wave for t in jobs).values()), dram, zero


def storage():
    # Logical allocations only: independent page spaces, not TT bank addresses.
    sizes = {'X': 160*PAGE}
    for e in '01':
        for op in N:
            sizes[op+e] = N[op]*PAGE
            if op in K:
                sizes[op.upper()+e] = K[op]*N[op]*320
    return sizes


def validate_ranges(bases):
    spans = sorted((bases[name], bases[name]+size) for name,size in storage().items())
    require(all(x[1] <= y[0] for x,y in zip(spans,spans[1:])), 'overlap')
    return spans[-1][1]


def bridge():
    # Byte IDs distinguish local padding from every byte of a compact page.
    tile = [None]*2048
    for i in range(8):
        block = [0]*256 if i not in (0,2) else list(range(1+i*128,257+i*128))
        tile[256*i:256*(i+1)] = block
    for i, value in enumerate(tile):
        face, byte = divmod(i,512)
        want = 1+256*face+byte if face < 2 and byte < 256 else 0
        require(value == want, 'bridge expansion')
    require(tile[:256]+tile[512:768] == list(range(1,513)), 'bridge compact')


def mapping(T, ids, routes, csr):
    # Each entry is (original token, flattened router slot), not a dense TT index.
    require(1 <= T <= 8 and len(routes) == 6*T, 'window')
    require(len(ids) == len(csr) == 2 and len(set(ids)) == 2 and all(0 <= i < 384 for i in ids), 'ids')
    require(all(csr), 'empty')
    owners = {}
    used = set()
    for e, group in enumerate(csr):
        for t, r in group:
            require(0 <= r < 6*T and r//6 == t, 'slot')
            require(r not in owners and (e,t) not in used, 'alias')
            require(routes[r] == ids[e], 'wrong expert')
            owners[r] = (e,t)
            used.add((e,t))
    require(set(owners) == {r for r,i in enumerate(routes) if i in ids}, 'missing route')
    return owners


def fixture(T, A, B):
    ids = (17, 313)
    routes = list(range(6))*T
    csr = ([], [])
    for e, mask in enumerate((A,B)):
        for t in reversed(range(T)):
            if mask >> t & 1:
                r = t*6+(t*5+3*e)%6
                routes[r] = ids[e]
                csr[e].append((t,r))
    return T, ids, routes, csr


def offset(t,c):
    return 2*((c//16)*128+t*16+c%16)


def bf16(f):
    bits, = unpack('<I', pack('<f', f))
    return pack('<H', (bits+32767+((bits>>16)&1))>>16)


def tag(e,t,c):
    # Rotate columns across rows/experts while keeping all BF16 tags finite.
    return 0x1000+((8191*e+7919*t+c)%0x6000)


def fake_device(tx, active):
    # Independent traversal in physical order; all active tokens computed by both.
    rx = [bytearray(),bytearray()]
    for page, face, t, col in product(range(160),range(2),range(8),range(16)):
        c = page*32+face*16+col
        i = len(rx[0])
        code = tag(2,t,c) if t in active else 0
        require(tx[i:i+2] == pack('<H',code), 'pack')
        for e in range(2):
            rx[e].extend(pack('<H',tag(e,t,c) if t in active else 0))
    return rx


def scatter(owners,rx):
    require(len(rx) == 2 and rx[0] is not rx[1] and all(len(x) == 81920 for x in rx), 'buffers')
    out = [None]*48
    for r,(e,t) in owners.items():
        row = bytearray()
        for c in range(WIDTH):
            i = offset(t,c)
            row.extend(b'\0\0'+rx[e][i:i+2])  # FP32 little-endian
        out[r] = row
    return out


def oracle(args,out):
    _, ids, routes, _ = args
    for r,row in enumerate(out):
        if r >= len(routes) or routes[r] not in ids:
            require(row is None, 'unowned')
        else:
            e = ids.index(routes[r])
            require(row == b''.join(pack('<I',tag(e,r//6,c)<<16) for c in range(WIDTH)), 'scatter')


def exercise(args):
    owners = mapping(*args)
    active = {t for _,t in owners.values()}
    tx = bytearray(81920)
    for t in active:
        for c in range(WIDTH):
            i = offset(t,c)
            f, = unpack('<f',pack('<I',tag(2,t,c)<<16))
            tx[i:i+2] = bf16(f)
    rx = fake_device(tx,active)
    oracle(args,scatter(owners,rx))
    return owners, rx


def reject(reason, fn, *args):
    try:
        fn(*args)
    except ValueError as err:
        if str(err) == reason:
            return
        raise
    raise RuntimeError('accepted '+reason)


def main():
    for mixed in (False,True):
        print('mixed',mixed,'waves,DRAM,local',verify(plan(mixed)))
    bridge()
    bases, total = {}, 0
    for name, size in storage().items():
        bases[name] = total
        total += size
    require(validate_ranges(bases) == 22585344, 'allocation')
    reject('overlap',validate_ranges,dict(bases, d1=bases['d0']+PAGE))
    print('bridge layout and',total,'logical bytes passed; partial overlap rejected')
    jobs = plan(True)
    for idx, reason, change in [
        (0,'core',dict(core=1)),(0,'writer',dict(dst='g1')),
        (0,'K length',dict(kt=72)),(0,'weight page',dict(nt=160)),
        (0,'weight page',dict(b='G1')),(288,'bridge inputs',dict(b='u1')),
        (-1,'activation order',dict(a='h0')),
        (-1,'writer',dict(n=99))]:
        bad = jobs.copy()
        bad[idx] = replace(jobs[idx],**change)
        # A reset n aliases an already produced down page before we check reads.
        reject(reason,verify,bad)
    reject('coverage',verify,jobs[:-1])
    def reverse(t):
        for group in reads(t):
            yield group[::-1]
    reject('activation order',verify,jobs,reverse)
    bad = jobs.copy()
    bad[288] = replace(bad[288],wave=0,core=109)
    # Move activation before producers and validate in execution order.
    reject('bridge dependency',verify,[bad[288]]+bad[:288]+bad[289:])
    bad = jobs.copy()
    bad[432] = replace(bad[432],wave=3,core=109)
    reject('hidden dependency',verify,bad)
    print('12 schedule negatives rejected')
    count = 0
    for T in range(1,9):
        for a,b in product(range(1,1<<T), repeat=2):
            owners = mapping(*fixture(T,a,b))
            require(len(owners) == a.bit_count()+b.bit_count(), 'route count')
            require(len({t for _,t in owners.values()}) == (a|b).bit_count(), 'union')
            count += 1
    print(count,'ordered nonempty mask pairs passed')
    for case in [(1,1,1),(4,5,10),(6,34,42),(8,129,144),(8,255,255)]:
        args = fixture(*case)
        owners,rx = exercise(args)
        print(case,'full-width pack/scatter passed')
    T, ids, routes, (a,b) = args
    reject('ids',mapping,T,(17,17),routes,(a,b))
    reject('window',mapping,9,ids,routes,(a,b))
    reject('empty',mapping,T,ids,routes,(a,[]))
    reject('alias',mapping,T,ids,routes,(a,b+[a[0]]))
    reject('slot',mapping,T,ids,routes,(a+[(0,7)],b))
    reject('wrong expert',mapping,T,ids,routes,(b,a))
    reject('missing route',mapping,T,ids,routes,(a[1:],b))
    reject('buffers',scatter,owners,[rx[0]]*2)
    reject('buffers',scatter,owners,[rx[0],rx[1][:-2]])
    reject('scatter',oracle,args,scatter(owners,rx[::-1]))
    print('10 host negatives rejected')


if __name__ == '__main__':
    main()
