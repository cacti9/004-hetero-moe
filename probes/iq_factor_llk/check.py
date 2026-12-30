"""Exact dyadic layout model + short assembly audit; not a Tensix emulator."""
from pathlib import Path
from random import Random
import re

out = Path(__file__).resolve().parents[2]/'.scratch/T108'


def addr(r,c):
    return (r//16*2+c//16)*256 + r%16*16 + c%16


def lanes(offset):
    # Offset in DEST rows; each 16x16 face remains full-stride.
    return [(offset & ~3)*16 + 16*i + 2*j + (offset//2)%2 for i in range(4) for j in range(8)]


def test(kt, rows):
    rng = Random(108)
    y = [None]*1024
    y[:512] = [0]*512
    expected = [[0]*32 for _ in range(8)]
    for _ in range(kt//8):
        d = [rng.randrange(-15,16)/256 for _ in range(32)]
        side = [None]*1024
        dots = []
        for g in range(8):
            x = [[rng.randrange(-7,8) if r<rows else 0 for _ in range(32)] for r in range(8)]
            p = [None]*1024
            for n in range(32):
                v = [rng.randrange(-1,2) for _ in range(32)]
                h = rng.randrange(16)
                alpha, delta = d[n]*(2*(h&7)+1), (-1 if h&8 else 1)/8
                side[addr(2*g,n)], side[addr(2*g+1,n)] = alpha, delta
                w = [d[n]*(1+2*(h%8))*(8*t+1-2*(h//8))/8 for t in v]
                for r,xr in enumerate(x):
                    p[addr(r,n)] = sum(a*b for a,b in zip(xr,v))
                    expected[r][n] += sum(a*b for a,b in zip(xr,w))
            for r,xr in enumerate(x):
                for j in range(8):
                    side[addr(16+4*(g//2)+r%4, 16*(g%2)+2*j+r//4)] = sum(xr)
            dots.append(p)
        assert None not in side
        for g,p in enumerate(dots):
            pair, parity = divmod(g,2)
            for col in (0,2,16,18):
                vec = [side[i] for i in lanes(4*pair+col)]
                # SFPTRANSP on 4 identical vectors: each subrow replicated four ways.
                scale, shift = [vec[8*r:8*r+8]*4 for r in (2*parity,2*parity+1)]
                for b in range(1 if rows==1 else 2):
                    sums = lanes(32+16*parity+4*pair+2*b)
                    for l,i in enumerate(lanes(col+4*b)):
                        y[i] += scale[l]*(shift[l]*side[sums[l]]+p[i])
    assert all(y[addr(r,c)] == expected[r][c] for r in range(8) for c in range(32))
    print(f'kt={kt} rows={rows}: 256 exact lane checks passed')


def audit(kt, rows):
    s = (out/f'kt{kt}r{rows}'/'trisc1.asm').read_text()
    # Pair backward branch, no inner branches; count mix of issued RISC and embedded TT ops.
    candidates = [m for m in re.finditer(r'^([0-9a-f]+) <(\.L\d+)>:\n((?:(?!\n\n).)*?\tbne\s+[^\n]+<\2>)',s,re.S|re.M) if 'sfptransp' in m[3]]
    m, = candidates
    body = m[3]
    words = re.findall(r'^\s*([a-f0-9]+):\s+[0-9a-f]{8}\s+(\w+)',body,re.M)
    assert all(int(pc,16)==int(m[1],16)+4*i for i,(pc,_) in enumerate(words))
    assert body.count('ttmop\t')==2 and body.count('sfptransp')==8
    assert body.count('sfpmad')==(16 if rows==1 else 32)
    for face in (4,5):
        assert body.count(f'ttzeroacc\t1,1,0,7,{face}')==2
    stores = [int(q) for q in re.findall(r'sfpstore\s+L6,(\d+),3,7',body)]
    assert stores == [c+4*b for c in (0,2,16,18) for b in range(1 if rows==1 else 2)]*2
    print(f'{m[1]}..{words[-1][0]} pair loop: {len(words)} instructions; x{kt//2} = {len(words)*kt//2}')

for kt in (160,72):
    for rows in (1,8):
        test(kt,rows)
        audit(kt,rows)
