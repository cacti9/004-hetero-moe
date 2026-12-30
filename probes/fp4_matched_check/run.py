"""T157. No export of weights, identifiers, captured activations or per-expert results."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import sys
from collections import Counter

os.nice(10)
sys.dont_write_bytecode = True
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[name] = '1'
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'probes'/p) for p in ('ista_alignment','iq_source','ista_qb2')]
import matched
import alignment as t137
import formats
# Avoid a shared top-level 'decode' alias with the private trace reader.
sys.modules['decode'] = matched.a.capture
import check as t096
from check import require

PINS = ('4a87092d5a22d8de5fb64ac92d3afd56b7e8c92ecfafcb7407fd32a09d04d287',
        '123ea9135df471f4fdd3b6d3fdf65c320f1fceaeefbc1ca220603709ab58e235',
        '1727e1b7e35e028023699359bfcd19ce2ad3e272dd5deadb5345dee542cf4b23')


def official(i):
    root = ROOT/'.scratch/T155'/str(i)
    ledger = t137.checked(root/'ranges.jsonl',PINS[i])
    pin = {row['done']:row['sha256'] for row in map(json.loads,ledger.splitlines()) if 'done' in row}
    result = {}
    for role,stem in t137.MAP.items():
        n,k = (5120,2304) if role=='down' else (2304,5120)
        def raw(name):
            return np.frombuffer(t137.checked(root/name,pin[name]),'u1').reshape(n,-1)
        b,s = raw(stem+'.weight'),raw(stem+'.scale')
        require(b.shape==(n,k//2) and s.shape==(n,k//32))
        w = t137.decode(b,s)
        for p in (0,1):
            c = (b>>(4*p))&15
            a = (c>>1)&3
            m = ((c&1)+2*(a>0)).astype('f')
            y = np.ldexp(np.where(c>=8,-m,m),np.maximum(a.astype('i2'),1)+s.repeat(16,1)-129)
            require(np.array_equal(w[:,p::2].view('u4'),y.view('u4')))
        require(np.isfinite(w).all())
        result[role] = w.T.copy(),s.T.copy()
    return result


def check_fp4(w,s,total,spans):
    # KN, no transform, gain or orientation selection. Per K32 and N16.
    d = np.ptp(s.reshape(-1,16),axis=1)
    spans.update({int(k):int(v) for k,v in zip(*np.unique(d,return_counts=True))})
    for first in range(0,len(w),256):
        v = abs(w[first:first+256]).reshape(-1,16)
        peak = v.max(1,keepdims=True)
        E = np.frexp(peak)[1]-1
        require(E.min()>=-120 and E.max()<=125)
        def reconstruct(unit,cap):
            return unit*np.minimum(cap,np.rint(v/unit))
        P = np.exp2(E.astype('f'))
        eight = reconstruct(P/64,127)
        ex = s[first//32:first//32+8].astype('i2').repeat(32,axis=0).reshape(-1,16)-127
        m = np.ldexp(v,1-ex)
        require(np.isin(m,[0,1,2,3,4,6,8,12]).all())
        exact = np.ldexp(m,ex-E+5)
        require(np.array_equal(eight!=v,(exact!=np.floor(exact))|(exact>127)))
        total['lanes'] += v.size
        total['bfp8_changed'] += int((eight!=v).sum())
        total['bfp8_sse'] += float(np.sum((eight-v)**2,dtype='d'))
        total['energy'] += float(np.sum(v*v,dtype='d'))
        losses = [np.sum((v-reconstruct(P/div,7))**2,axis=1,dtype='d') for div in (16,8,4,2)]
        total['kn_stock_sse'] += float(losses[2].sum())
        total['kn_mse_sse'] += float(np.minimum.reduce(losses).sum())


def study(fd,keys,grid):
    st = os.fstat(fd)
    require(stat.S_ISREG(st.st_mode) and st.st_size==t096.SIZE)
    base = t096.offsets(os.pread(fd,65536,0),os.pread(fd,4570961,241044553728),os.pread(fd,1229,115334971392))
    require(len(keys)==len(set(keys))==3 and all(l in base and 0<=e<384 for l,e in keys))
    records, totals, spans = [], {r:Counter() for r in t137.MAP}, Counter()
    for i,key in enumerate(keys):
        f = official(i)
        raw = t096.read_slice(fd,base,*key)
        iq = formats.decode_iq(raw,grid).reshape(3,-1)
        require(np.isfinite(iq).all())
        for j in np.linspace(0,len(raw)//50-1,64,dtype=int):
            ref = formats.iq_scalar(raw[50*j:50*j+50],grid.astype('i4'))
            require(np.array_equal(iq.reshape(-1,256)[j],ref))
        q = {r:a.reshape(f[r][0].shape[::-1]).T.copy() for r,a in zip(t137.MAP,iq)}
        for r,(w,s) in f.items():
            alt = {'gate':'up','up':'gate'}.get(r)
            row = t137.screen(w,q[r],q.get(alt))
            require(row['passes'])
            records.append(row)
            check_fp4(w,s,totals[r],spans)
        del f, q, raw, iq
    require(os.fstat(fd).st_mtime_ns==st.st_mtime_ns and len(records)==9)
    ranges = {k:[float(min(row[k] for row in records)),float(max(row[k] for row in records))]
              for k in records[0] if k not in ('controls','passes')}
    negatives = {k:float(max(abs(row['controls'][k]) for row in records if k in row['controls']))
                 for k in records[0]['controls']}
    totals['all'] = Counter({k:sum(t[k] for t in totals.values()) for k in totals['gate']})
    require(totals['all']['lanes']==106168320 and sum(spans.values())==207360)
    accuracy = {r:{**{k[:-4]+'_rel':(t[k]/t['energy'])**.5 for k in t if k.endswith('_sse')},
                   'lanes':t['lanes'],'bfp8_changed':t['bfp8_changed']} for r,t in totals.items()}
    return dict(passed=9,screen_ranges=ranges,max_abs_control=negatives,n16_k32_spans=spans,accuracy=accuracy)


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        matched.main(False)
    keys = matched.keys()
    require(t096.capture.NAME==matched.a.capture.NAME and t096.SLICE==6912000)
    grid = formats.cpu_grid(ROOT/'.scratch/T003/basalt/include/basalt/ggml/ggml_common.h')
    fd = os.open(t096.PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        result = study(fd,keys,grid)
    finally:
        os.close(fd)
    print(json.dumps(result,allow_nan=False,indent=2))

if __name__=='__main__':
    try:
        np.seterr(invalid='raise',divide='raise',over='raise')
        main()
    except Exception:
        raise SystemExit('STOP: T157 fixture, coordinate or arithmetic check failed') from None
