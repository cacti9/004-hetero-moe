#!/usr/bin/env python3
"""T019 CPU-only weight LS and expert fidelity. Launch via offline.sh."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '.scratch/T019'
T014 = ROOT / '.scratch/T014'
T016 = ROOT / '.scratch/T016'
NAMES = ('gate', 'up', 'down')
SEEDS = (42, 137, 2027)
ROWS = 16
INPUT_SCALES = (1., 16.)
VARIANTS = ('unscaled', 'matrix', 'column')
EXPECTED_BLOB = '91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b0b5d9f1877162fdbb3fb60c'
EXPECTED_METAL = 'b96c835dca493742d8f8cec44d33116e436ea0feebef2c904ad9a2906c7427d7'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def bf16_rne(x):
    """Direct FP64 -> BF16 ties-to-even for these normal, positive scales."""
    x = np.asarray(x, dtype=np.float64)
    assert np.all(np.isfinite(x) & (x >= 2.**-126) & (x < 2.**127))
    step = np.ldexp(1., np.frexp(x)[1] - 8)
    value = (np.rint(x / step) * step).astype(np.float32)
    bits = value.view(np.uint32)
    assert np.all((bits & 0xffff) == 0)
    return value, (bits >> 16).astype('<u2')


def scores(ww, qq, wq):
    """Moment-based flattened metrics; directional components resolve gain vs angle."""
    ratio = np.sqrt(qq / ww)
    cos = np.clip(wq / np.sqrt(ww * qq), -1., 1.)
    angle = np.sqrt(max(0., 1. - cos * cos))
    return dict(relative_l2=float(np.sqrt(max(0., (ww + qq - 2*wq) / ww))),
                cosine=float(cos), norm_ratio=float(ratio),
                directional_sine=float(angle),
                orthogonal_relative_l2=float(ratio * angle),
                parallel_signed_relative_error=float(wq / ww - 1.))


def metric(ref, pred):
    a = np.asarray(ref, dtype=np.float64).ravel()
    b = np.asarray(pred, dtype=np.float64).ravel()
    return scores(a @ a, b @ b, a @ b)


def packed_weight(w, name):
    k, n = w.shape
    inp = OUT / 'input.f32'
    prefix = OUT / name
    packed = prefix.with_suffix('.packed')
    decoded = prefix.with_suffix('.f32')
    # Same T016 TT tile ordering and binary; fit never sees or mutates packed bytes.
    np.ascontiguousarray(w.reshape(k//32, 32, n//32, 32).transpose(0, 2, 1, 3), dtype='<f4').tofile(inp)
    run = subprocess.run([str(T016 / 'metal'), str(inp), str(prefix), '2'], cwd=OUT,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(run.stdout, end='', flush=True)
    run.check_returncode()
    assert 'all device driver calls will be mocked' in run.stdout
    assert packed.stat().st_size == (k*n//1024)*320
    assert decoded.stat().st_size == k*n*4
    q = np.fromfile(decoded, dtype='<f4').reshape(k//32, n//32, 32, 32).transpose(0, 2, 1, 3).reshape(k, n)
    inp.unlink()
    decoded.unlink()
    return q, dict(bytes=packed.stat().st_size, sha256=sha_file(packed))


def stats(s):
    return dict(zip(('min', 'p05', 'median', 'p95', 'max'), map(float, np.percentile(s, [0, 5, 50, 95, 100]))))


def fit(w, q, name):
    ww = np.einsum('ij,ij->j', w, w, dtype=np.float64)
    qq = np.einsum('ij,ij->j', q, q, dtype=np.float64)
    wq = np.einsum('ij,ij->j', w, q, dtype=np.float64)
    # For a zero column the loss is constant; use identity. None in this sample.
    exact_col = np.divide(wq, qq, out=np.ones_like(wq), where=qq > 0)
    exact_mat = wq.sum() / qq.sum()
    scales = {'unscaled': np.float32(1.)}
    info = {'zero_decoded_columns': int(np.count_nonzero(qq == 0)), 'variants': {}}
    for label, exact in (('matrix', exact_mat), ('column', exact_col)):
        scales[label], bits = bf16_rne(exact)
        path = OUT / f'{name}.{label}.bf16'
        bits.tofile(path)
        info[label] = dict(bytes=path.stat().st_size, sha256=sha_file(path),
                           exact=stats(exact), bf16=stats(scales[label]),
                           distinct_bf16=int(np.unique(bits).size))
    for label, scale in (*scales.items(), ('column_unrounded_weight_bound', exact_col)):
        s = np.asarray(scale, dtype=np.float64)
        info['variants'][label] = scores(ww.sum(), (qq*s*s).sum(), (wq*s).sum())
    # Per-column angles are invariant under positive column scales, unlike global cosine.
    active = (qq > 0) & (ww > 0)
    info['per_column_cosine_invariant'] = stats(wq[active] / np.sqrt(ww[active]*qq[active]))
    return scales, info


def activate(g, u, limit):
    g = np.minimum(g, limit)
    u = np.clip(u, -limit, limit)
    return (g/(1. + np.exp(-np.clip(g, -80., 80.)))) * u


def clip_rates(g, u, limit):
    return {'gate': float(np.mean(g > limit)), 'up': float(np.mean(np.abs(u) > limit))}


def evaluate(w, q, scales, limit):
    output = {}
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        x = rng.standard_normal((ROWS, w['gate'].shape[0]), dtype=np.float32)
        output[str(seed)] = cases = {}
        for input_scale in INPUT_SCALES:
            xx = x * input_scale
            g_ref, u_ref = xx @ w['gate'], xx @ w['up']
            h_ref = activate(g_ref, u_ref, limit)
            y_ref = h_ref @ w['down']
            g_raw, u_raw = xx @ q['gate'], xx @ q['up']
            d_raw = h_ref @ q['down']
            cases[str(input_scale)] = case = {'reference_clip': clip_rates(g_ref, u_ref, limit), 'variants': {}}
            for label in VARIANTS:
                g = g_raw * scales['gate'][label]
                u = u_raw * scales['up'][label]
                sd = scales['down'][label]
                d = d_raw * sd
                y = (activate(g, u, limit) @ q['down']) * sd
                case['variants'][label] = dict(
                    clip=clip_rates(g, u, limit), gate_projection=metric(g_ref, g),
                    up_projection=metric(u_ref, u), down_projection=metric(y_ref, d),
                    expert_gate=metric(y_ref, activate(g, u_ref, limit) @ w['down']),
                    expert_up=metric(y_ref, activate(g_ref, u, limit) @ w['down']),
                    expert_down=metric(y_ref, d), expert_all=metric(y_ref, y))
    return output


def verify_t016(out, prior):
    pairs = []
    for name in NAMES:
        cur = out['weights'][name]
        old = prior['weights'][name]['2']
        assert cur['sha256_float64'] == prior['weights'][name]['sha256_float64']
        assert cur['shape_K_N'] == prior['weights'][name]['shape_K_N']
        pairs.append((cur['decoded_zero_fraction'], old['zero_fraction']))
        pairs.extend((cur['fit']['variants']['unscaled'][key], old[key]) for key in ('relative_l2', 'cosine'))
    for scale in INPUT_SCALES:
        cur = out['runs']['42'][str(scale)]
        old = prior['runs'][str(scale)]
        for name in ('gate', 'up'):
            key = f'clipped_{name}_fraction'
            pairs.extend(((cur['reference_clip'][name], old[key]),
                          (cur['variants']['unscaled']['clip'][name], old['formats']['2'][key])))
        for name, expected in old['formats']['2'].items():
            if isinstance(expected, dict):
                pairs.extend((cur['variants']['unscaled'][name][key], val) for key, val in expected.items())
    max_abs = max(abs(a-b) for a, b in pairs)
    assert max_abs < 1.e-7, max_abs
    return {'comparisons': len(pairs), 'maximum_absolute_delta': max_abs, 'absolute_tolerance': 1.e-7}


def main():
    assert not os.path.exists('/dev/tenstorrent') and not os.path.exists('/dev/nvidia0')
    desc = Path(os.environ['TT_METAL_RUNTIME_ROOT']) / 'tt_metal/third_party/tt-cluster-descriptors/blackhole/p100_cluster_desc/p100_cluster_desc.yaml'
    assert desc.is_file() and Path(os.environ['TT_METAL_MOCK_CLUSTER_DESC_PATH']) == desc
    assert sha_file(T016 / 'metal') == EXPECTED_METAL
    # Exact-half ties round to even in both directions; near-half rounds directly from FP64.
    half = 1.+2.**-8
    _, bits = bf16_rne([np.nextafter(half, 0.), half, np.nextafter(half, 2.), 1.+3.*2.**-8])
    assert bits.tolist() == [0x3f80, 0x3f80, 0x3f81, 0x3f82]
    for a, b, want in (([1., 0.], [2., 0.], (1., 1., 2., 0.)),
                       ([1., 0.], [0., 1.], (np.sqrt(2.), 0., 1., 1.))):
        m = metric(a, b)
        assert tuple(m[k] for k in ('relative_l2', 'cosine', 'norm_ratio', 'orthogonal_relative_l2')) == want

    # Use T014's pinned tool-loader solely for local STQ decode (no fetch routine).
    sys.path.insert(0, str(ROOT / 'scripts'))
    import stq_fetch as sf
    sf.load_tools(True)
    import stq
    cb = stq.table('pair1-w16-v1')
    assert stq.digest_of(cb[0], cb[2], cb[3]) == 'c089b4eb'
    clamp_src = 'src/models/deepseek41/dspark_moe.cu'
    pinned = subprocess.check_output(['git', '-C', str(sf.TOOLS), 'show', f'{sf.BASALT_REV}:{clamp_src}'])
    assert pinned == (sf.TOOLS / clamp_src).read_bytes()
    sample = json.loads((T014 / 'sample.json').read_text())
    prior = json.loads((T016 / 'results.json').read_text())
    raw = (T014 / 'expert-L000-E000.bin').read_bytes()
    assert sha(raw) == sample['sha256'] == EXPECTED_BLOB
    e, f = sample['embedding'], sample['expert_ff']
    limit = json.loads((T014 / 'meta.json').read_text())['geometry']['swiglu_clamp_exp'][0]
    assert limit == 10.
    out = {'method': {'expert': 'L000/E000', 'stq_blob_sha256': EXPECTED_BLOB,
                      't016_binary_sha256': EXPECTED_METAL, 'numpy': np.__version__,
                      'original_seed': SEEDS[0], 'held_out_seeds': list(SEEDS[1:]), 'rows_per_seed': ROWS,
                      'input_scales': INPUT_SCALES, 'clamp': limit}, 'weights': {}}
    w, q, scales = {}, {}, {}
    offset, scale_offset = 0, sum(sample['trellis_bytes'])
    for name, k, n, rate, win, size in zip(NAMES, (e,e,f), (f,f,e), sample['rates_n'], sample['windows'], sample['trellis_bytes']):
        pm = np.frombuffer(raw, '<u2', count=size//2, offset=offset).reshape(n//32, k//16, 2, rate)
        su = np.frombuffer(raw, '<f2', count=k, offset=scale_offset)
        sv = np.frombuffer(raw, '<f2', count=n, offset=scale_offset+2*k)
        offset += size
        scale_offset += 2*(k+n)
        full = stq.weight(stq.pair_major_to_pack(pm,k//16,n//16,rate), su, sv, rate, window=win)
        h = sha(full.astype('<f8', copy=False).tobytes())
        assert h == next(c['float64_le_sha256'] for c in sample['matrix_checks'] if c['matrix'] == name)
        assert full.shape == (k, n) and np.isfinite(full).all()
        w[name] = full.astype(np.float32)
        del full
        q[name], packed = packed_weight(w[name], name)
        scales[name], fit_info = fit(w[name], q[name], name)
        out['weights'][name] = dict(shape_K_N=[k,n], sha256_float64=h, packed=packed,
                                    decoded_zero_fraction=float(np.mean(q[name] == 0)), fit=fit_info)
    assert scale_offset == len(raw)
    out['runs'] = evaluate(w, q, scales, limit)
    out['t016_unscaled_reproduction'] = verify_t016(out, prior)
    for name in NAMES:
        assert sha_file(OUT / f'{name}.packed') == out['weights'][name]['packed']['sha256']
    out['storage'] = {'packed_bytes': sum(x['packed']['bytes'] for x in out['weights'].values()),
                      'sidecar_bytes': {'unscaled': 0, **{v: sum(x['fit'][v]['bytes'] for x in out['weights'].values())
                                                         for v in ('matrix', 'column')}}}
    path = OUT / 'results.json'
    path.write_text(json.dumps(out, indent=2, allow_nan=False) + '\n')
    print(f'PASS: {path}; T016 unscaled match: {out["t016_unscaled_reproduction"]}; packed SHA-256 unchanged by fitting/evaluation')


if __name__ == '__main__':
    main()
