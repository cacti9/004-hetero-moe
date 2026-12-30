"""Scalar FP32 semantics check of emitted Nano body, NOT a Blackhole simulator."""
import math, pathlib, re, struct

u = struct.Struct('<I')
f = struct.Struct('<f')
def bits(x): return u.unpack(f.pack(x))[0]
def val(x): return f.unpack(u.pack(x & 0xffffffff))[0]
def fp(x): return val(bits(x))

body = pathlib.Path('build/bh_gsq_sfpu.inc').read_text().split('void sfpu_nano_body(void) {')[1].split('}')[0]
ops = [(op, list(map(int, re.findall(r'(\d+)u', arg)))) for op,arg in re.findall(r'TTI_SFP(\w+)\((.*?)\);', body)]
assert [a[2:] for op,a in ops if op=='STORE']==[[0,0],[1,2]]

def sim(x):
    r = [0.]*16
    r[10],r[13],r[14] = 1.,val(0x3fb8aa3b),val(0x3f317218)
    enabled, out = True, {}
    for op,arg in ops:
        a,b,c,*tail=arg
        if op=='ENCC': enabled=True; continue
        if not enabled: continue
        if op=='LOAD': r[a]=x if tail[0]==0 else -x
        elif op=='STORE': out[tail[0]]=r[a]
        elif op=='SWAP': assert b==9 and tail==[9]; r[c]=max(0.,r[c])
        elif op=='LOADI': r[a]=val(c<<16 if b in (0,8) else (bits(r[a])&0xffff0000)|c)
        elif op=='ADDI': r[b]=fp(r[b]+val(a<<16))
        elif op=='MOV': r[c]=r[b]
        elif op=='IADD':
            v=(bits(r[b])+(a if a<2048 else a-4096))&0xffffffff
            r[c]=val(v)
            if tail==[9]: enabled=v<0x80000000
        elif op=='SETEXP': r[c]=val((bits(r[c])&255)<<23)
        elif op=='ARECIP': r[c]=fp(1/r[b]) # ideal reciprocal seed
        elif op in ('MAD','MUL','ADD'):
            dst,m=tail
            r[dst]=fp((-1 if m&1 else 1)*r[a]*r[b]+(-1 if m&2 else 1)*r[c])
        else: raise ValueError(op)
    return out

peak=0.
for x in [0.,1e-8,1e-5,1.,16.,160.,1e6]+[i/16 for i in range(-16,2601)]:
    for off,y in sim(x).items():
        v=x if off==0 else -x
        ref=max(0,16*math.tanh(v/16))**2
        if v<=0: assert y==0
        peak=max(peak,abs(y-ref))
        assert abs(y-ref)<.001,(v,y,ref)
print(f'PASS {len(ops)} emitted SFPU instructions (ideal seed), max |error|={peak:.6g} before BF16')
