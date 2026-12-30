"""T098: local only. No output except aggregate metrics or a constant failure message."""
from pathlib import Path
import json
import os
import stat
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'probes'/p) for p in ('ista_alignment', 'ista_encoder')]
import check as align
import run_encoder as enc
from run_encoder import q

N, K = align.N, align.K
CAPTURE = ROOT/'.scratch/T097/on/capture'/align.capture.NAME
VARIANTS = ('decoded_fp32', 'decoded_boundary', 'iq_bf16', 'tuned', 'tuned_gain')


def evaluate(w, x, synthetic):
    # Unmodified T066 local gain fit, on independent inputs before scoring.
    z = {k: enc.encode(v, 2**(.4) if k == 'down' else 1.) for k, v in w.items()}
    ref = q.expert(w, synthetic, 10.)[3]
    cand = q.expert(z, synthetic, 10.)[3]
    gain = q.bf16(np.array([enc.cal.gain(ref, cand)], dtype='f'))[0]
    align.require(np.isfinite(gain) and gain > 0)
    b = {k: q.bf16(v) for k, v in w.items()}
    tuned = q.expert(z, x, 10., True)[3]
    return (q.expert(w, x, 10.)[3], q.expert(w, x, 10., True)[3],
            q.expert(b, x, 10., True)[3], tuned, tuned*gain)


def generate(rows, fd):
    st = os.fstat(fd)
    align.require(stat.S_ISREG(st.st_mode) and st.st_size == align.SIZE)
    base = align.offsets(os.pread(fd, 65536, 0), os.pread(fd, 4570961, 241044553728),
                         os.pread(fd, 1229, 115334971392))
    grid = q.cpu_grid(q.BASALT/'include/basalt/ggml/ggml_common.h')
    synthetic = np.random.default_rng(57001).standard_normal((32, N), dtype='f')
    synthetic /= np.sqrt(np.mean(synthetic*synthetic, axis=1, keepdims=True))
    jobs = {}
    for i, r in enumerate(rows):
        for j, e in enumerate(r.ids):
            jobs.setdefault((r.layer, e), []).append((i,j))
    out = np.full((len(VARIANTS),len(rows),K,N), np.nan, dtype='f')
    for key, items in sorted(jobs.items()):
        data = align.read_slice(fd, base, *key)
        raw = q.decode_iq(data, grid).reshape(3, -1)
        w = {r: m.reshape((N,2304) if r=='down' else (2304,N)) for r,m in zip(q.ROLES,raw)}
        ix, jx = zip(*items)
        x = np.array([rows[i].x for i in ix], dtype='f')
        out[:, ix, jx, :] = np.stack(evaluate(w, x, synthetic))
        del raw, w, data
    align.require(np.isfinite(out).all() and os.fstat(fd).st_mtime_ns == st.st_mtime_ns)
    return dict(zip(VARIANTS, out)), len(jobs)


def metrics(y, pred):
    y, pred = (a.reshape(-1, N).astype('d') for a in (y,pred))
    yn = np.linalg.norm(y, axis=1)
    pn = np.linalg.norm(pred, axis=1)
    align.require((yn>0).all() and (pn>0).all())
    rel = np.linalg.norm(pred-y, axis=1)/yn
    cos = (y*pred).sum(1)/(yn*pn)
    return dict(n=len(rel), rel_median=float(np.median(rel)), rel_p95=float(np.percentile(rel,95)),
                cos_p05=float(np.percentile(cos,5)), cos_median=float(np.median(cos)),
                cos_p95=float(np.percentile(cos,95)))


def routed(y, wt):
    # Explicit ordered FP32 products and additions, no shared expert.
    s = np.zeros((len(y),N), dtype='f')
    for j in range(K):
        s += y[:,j]*wt[:,j,None]
    return s


def compare(y, p, wt, cpu):
    s = routed(y, wt)
    a, k = np.nonzero(cpu)
    # One output replaced for each CPU slot, recompute the six-term sum in order.
    one = y[a].copy()
    one[np.arange(len(a)),k] = p[a,k]
    return dict(slot=metrics(y,p), cpu_slot=metrics(y[cpu],p[cpu]), gpu_slot=metrics(y[~cpu],p[~cpu]),
                all_sum=metrics(s,routed(p,wt)),
                cpu_sum=metrics(s,routed(np.where(cpu[:,:,None],p,y),wt)),
                one_cpu_sum=metrics(s[a],routed(one,wt[a])))


def main():
    rows = align.capture.load(CAPTURE)
    cpu = np.array([[not (r.gpu_mask & (1<<j)) for j in range(K)] for r in rows])
    align.require(len(rows)==72 and cpu.sum()==307 and cpu.any(axis=1).all())
    fd = os.open(align.PACK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        variants, unique = generate(rows, fd)
    finally:
        os.close(fd)
    wt = np.array([r.weights for r in rows],dtype='f')
    y = np.array([r.y for r in rows],dtype='f')
    result = dict(anchors=len(rows), distinct_experts=unique,
                  vs_native={k:compare(y,p,wt,cpu) for k,p in variants.items()},
                  vs_decoded_boundary={k:metrics(variants['decoded_boundary'],variants[k])
                                       for k in ('iq_bf16','tuned','tuned_gain')})
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    try:
        np.seterr(invalid='raise', divide='raise', over='raise')
        main()
    except Exception:
        raise SystemExit('T098 rejected: validation or replay failed') from None
