#!/usr/bin/env python3
"""CPU-only L0 E0: one bounded pack pread, no upstream imports or scripts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct

import numpy as np

from formats import (GRID_SHA256, LAYOUT, compact_grid, cpu_grid, decode_iq,
                     iq_scalar, pack_strip, scalar_pack, unpack_strip)

ROOT = Path(__file__).resolve().parents[2]
BASALT = ROOT / '.scratch/T003/basalt'
PACK = ROOT / '.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
SIZE = 241049124689
SLICE = 6912000
SEED = 54001
N = 32
ROLES = ('gate', 'up', 'down')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_expert(pack, samples):
    h = (samples / 'header').read_bytes()
    magic, v, n, size, part, extra = struct.unpack_from('<8sIIQBB', h)
    require(len(h) == 65536 and magic == b'BASALTMF' and v == 2 and size == SIZE
            and part == extra == 0 and 0 < n <= (len(h) - 64)//128, 'Unexpected pack header')
    secs = {}
    for i in range(n):
        name, off, length, digest, pt, _ = struct.unpack_from('<64sQQ32sB15s', h, 64+128*i)
        name = name.rstrip(b'\0').decode('ascii')
        require(name not in secs and 65536 <= off <= size - length and pt == 0, 'Invalid pack section')
        secs[name] = off, length, digest.hex()
    meta, layout = ((samples / s).read_bytes() for s in ('meta', 'experts.layout'))
    for name, data in [('meta', meta), ('experts.layout', layout)]:
        require((len(data), sha(data)) == secs[name][1:], f'{name} length/digest mismatch')
    m = json.loads(meta)
    g = m['geometry']
    emb, ff, count = (g[k] for k in ('embedding_length', 'expert_feed_forward_length', 'expert_count'))
    lim = g['swiglu_clamp_exp'][0]
    require((m['arch'], m['gguf_kv']['general.name'], emb, ff, count, lim) ==
            ('deepseek41', 'DeepSeek-V4.1-Flash-1214 GSQ-RCO IQ1_M', 5120, 2304, 384, 10.), 'Wrong recipe')
    lines = layout.decode('ascii').splitlines()
    match = re.fullmatch(r'# experts v5: layer gu_type d_type offset blob_bytes \(n_expert (\d+), total (\d+)\)', lines[0])
    base, section_bytes, _ = secs['experts']
    require(match and tuple(map(int, match.groups())) == (count, section_bytes)
            and len(lines) == 1 + g['block_count'], 'Not expected v5 layout')
    layer, gu, down, off, blob = map(int, lines[1].split())
    require((layer, gu, down, off, blob) == (0, 19, 19, 0, SLICE)
            and blob*count <= section_bytes and blob == 3 * emb * ff//256*50,
            'L0 E0 is not expected IQ1_S geometry')
    fd = os.open(pack, os.O_RDONLY | os.O_CLOEXEC)
    try:
        require(os.fstat(fd).st_size == size, 'Local pack size mismatch')
        data = os.pread(fd, blob, base + off)
    finally:
        os.close(fd)
    require(len(data) == blob, 'Short expert read')
    return data, (emb, ff, lim), {'offset': base + off, 'bytes': blob, 'sha256': sha(data),
                                  'header_sha256': sha(h), 'meta_sha256': sha(meta), 'layout_sha256': sha(layout)}


def iq_checks(grid, compact, data, rng):
    np.testing.assert_array_equal(grid, compact)
    # Exhaust all 2048 indices, exercise alternating delta, all eight scales.
    blocks = bytearray()
    for b in range(64):
        words = []
        for g in range(8):
            hi = (b*32 + g*4) >> 8
            words.append(hi*0x249 | g*0x1000 | ((g & 1)*0x8000))
        blocks.extend(struct.pack('<e32B8H', (-1 if b & 1 else 1)*0.03125,
                                  *((b*32 + i) % 256 for i in range(32)), *words))
    worst = 0.
    roles = {}
    decoded = decode_iq(blocks, grid)
    for i, arr in enumerate(decoded):
        np.testing.assert_array_equal(arr, iq_scalar(blocks[50*i:50*i+50], compact))
    n = len(data)//150
    for role_id, role in enumerate(ROLES):
        indices = np.unique(np.r_[0, n-1, rng.choice(n-2, 256, replace=False)+1])
        for i in indices + role_id*n:
            block = data[50*i:50*i+50]
            a = decode_iq(block, grid)[0]
            b = iq_scalar(block, compact)
            np.testing.assert_array_equal(a.view(np.uint32), b.view(np.uint32))
            worst = max(worst, float(np.max(np.abs(a-b))))
        roles[role] = len(indices)
    return {'grid_sha256': GRID_SHA256, 'grid_entries': len(grid), 'fixture_blocks': len(decoded),
            'real_blocks_checked_bitwise': roles, 'max_abs_difference': worst}


def pack_checks():
    w = np.zeros((16, 16), dtype=np.float32)
    w[0, 6], w[1, 6], w[15, 6] = 1, -1, -1
    hot = bytearray(80)
    hot[6], hot[16+6*4], hot[16+6*4+3] = 127, 13, 192
    cold = bytearray(56)
    cold[1], cold[5], cold[8+6*3] = 127, 32, 7
    expanded = hot[:]
    expanded[4:8] = bytes([127]*4)
    for kind, expected in [('hot', hot), ('cold', cold)]:
        assert pack_strip(w, kind) == scalar_pack(w, kind) == expected
        assert pack_strip(np.zeros_like(w), kind) == bytes(sum(LAYOUT[kind]))
        recon, lut = unpack_strip(expected, 16, kind)
        np.testing.assert_array_equal(recon, w)
        if kind == 'cold':
            assert lut == expanded
    w[2, 6], w[3, 6] = .5, -np.nextafter(np.float32(.5), np.float32(0))
    assert pack_strip(w, 'hot')[16+6*4] == 29  # exact half included, just below omitted
    a = np.array([0x3fb504f2, 0x3fb504f3], dtype=np.uint32).view(np.float32)
    # One nonzero entry per group makes the refined mean equal that entry.
    w.fill(0)
    w[0, 0], w[0, 4] = a
    assert pack_strip(w, 'cold')[:4] == bytes([127, 128, 0, 0])
    w = np.random.default_rng(SEED+2).normal(size=(16, 2064)).astype(np.float32)
    for kind in LAYOUT:
        assert pack_strip(w, kind) == scalar_pack(w, kind)
    return 'Known payload offsets/bytes, zeros, hot half threshold, cold mantissa boundary, and 2048+16 K split'


def pack_shard(w, kind, strips):
    h = hashlib.sha256()
    exp_hash = hashlib.sha256()
    out = np.empty_like(w)
    total = expanded_total = 0
    for r in range(0, w.shape[0], 16):
        strip = w[r:r+16]
        b = pack_strip(strip, kind)
        assert len(b) == strip.size//256*sum(LAYOUT[kind])
        if r in strips:
            assert b == scalar_pack(strip, kind), f'{kind} scalar disagreement at row {r}'
        recon, expanded = unpack_strip(b, w.shape[1], kind)
        if expanded:
            np.testing.assert_array_equal(recon, unpack_strip(expanded, w.shape[1], 'hot')[0])
            exp_hash.update(expanded)
            expanded_total += len(expanded)
        total += len(b)
        h.update(b)
        out[r:r+16] = recon
    return out, {'bytes': total, 'sha256': h.hexdigest(), 'oracle_strips': sorted(strips),
                 **({'expanded_bytes': expanded_total, 'expanded_sha256': exp_hash.hexdigest()} if expanded_total else {})}


def stats(a, b):
    a = a.astype(np.float64).ravel()
    b = b.astype(np.float64).ravel()
    delta = b - a
    er2 = float(np.dot(delta, delta))
    aa, bb = float(np.dot(a, a)), float(np.dot(b, b))
    return {'rel_l2': (er2 / aa)**.5, 'cosine': float(np.dot(a,b))/(aa*bb)**.5,
            'rmse': (er2 / a.size)**.5, 'max_abs': float(np.max(np.abs(delta)))}


def bf16(x):
    u = x.view(np.uint32)
    return ((u + np.uint32(0x7fff) + ((u >> 16) & 1)) & np.uint32(0xffff0000)).view(np.float32)


def expert(w, x, lim, bf16_proxy=False):
    x = bf16(x) if bf16_proxy else x
    g, u = (x @ w[r].T for r in ('gate', 'up'))
    gc = np.minimum(g, lim)
    uc = np.clip(u, -lim, lim)
    # Stable sigmoid for stress inputs; no negative gate clamp.
    e = np.exp(-np.abs(gc))
    sig = np.where(gc >= 0, 1/(1+e), e/(1+e))
    h = gc * sig * uc
    if bf16_proxy:
        h = bf16(h)
    y = down_proj(w['down'], h, bf16_proxy)
    return g, u, h, y


def down_proj(w, h, bf16_proxy=False):
    parts = [p @ q.T for p,q in zip(np.split(h, 4, axis=1), np.split(w, 4, axis=1))]
    if bf16_proxy:
        parts = [bf16(p) for p in parts]  # synthetic route weight one, one expert per partial
    return ((parts[0]+parts[1])+parts[2])+parts[3]


def run(pack, samples, basalt, llama_header):
    data, (emb, ff, lim), source = read_expert(pack, samples)
    grid = cpu_grid(basalt / 'include/basalt/ggml/ggml_common.h')
    compact = compact_grid(basalt / 'tools/ggufq.py')
    if llama_header:
        np.testing.assert_array_equal(cpu_grid(llama_header), grid)
    iq_check = iq_checks(grid, compact, data, np.random.default_rng(SEED+1))
    fixture_check = pack_checks()
    w = {}
    m = len(data)//3
    for i, role in enumerate(ROLES):
        w[role] = decode_iq(memoryview(data)[i*m:(i+1)*m], grid).reshape(
            (emb, ff) if role == 'down' else (ff, emb))
        assert np.isfinite(w[role]).all()
    source['projection_sha256'] = {r: sha(memoryview(data)[i*m:(i+1)*m]) for i,r in enumerate(ROLES)}
    rms = np.repeat(np.array([.25, 1., 4.], dtype=np.float32), N)
    x = np.random.default_rng(SEED).standard_normal((len(rms), emb), dtype=np.float32)
    x *= (rms / np.sqrt(np.mean(x*x, axis=1)))[:, None]
    ref = expert(w, x, lim)
    ref_bf16 = expert(w, x, lim, True)
    evidence = {'pack': source, 'iq_checks': iq_check, 'llama_cpu_grid_checked': bool(llama_header),
                'pack_fixtures': fixture_check, 'seed': SEED, 'n_per_rms': N, 'numpy': np.__version__,
                'input_sha256': sha(x.astype('<f4').tobytes()), 'weight': {}, 'bytes': {}, 'probe': {}}
    for kind, record in [('hot', 2764800), ('cold', 1935360)]:
        rec, metrics, qw = [], {}, {}
        for c in range(4):
            rec.append({})
        for role in ROLES:
            axis = int(role == 'down')
            shards = np.split(w[role], 4, axis=axis)
            recons = []
            for i, shard in enumerate(shards):
                rows = {0, (shard.shape[0]//32)*16, shard.shape[0]-16}
                recon, info = pack_shard(shard, kind, rows)
                rec[i][role] = info
                recons.append(recon)
            qw[role] = np.concatenate(recons, axis=axis)
            metrics[role] = stats(w[role], qw[role])
        byte_totals = [sum(item['bytes'] for item in chip.values()) for chip in rec]
        assert byte_totals == [record]*4
        evidence['bytes'][kind] = {'total': sum(byte_totals), 'bytes_per_chip': record, 'chip_shards': rec}
        evidence['weight'][kind] = metrics
        g, u, h, y = expert(qw, x, lim)
        # Same reference hidden vector on both sides so this isolates down weights.
        d = down_proj(qw['down'], ref[2])
        ybf = expert(qw, x, lim, True)[3]
        for i, s in enumerate((.25, 1., 4.)):
            sel = slice(i*N, (i+1)*N)
            target = evidence['probe'].setdefault(str(s), {})
            target['iq_bf16_boundary_vs_f32_expert'] = stats(ref[3][sel], ref_bf16[3][sel])
            target['iq_gate_up_clamp_fraction'] = [float(np.mean(ref[0][sel] > lim)),
                                                    float(np.mean(np.abs(ref[1][sel]) > lim))]
            target[kind] = {label: stats(a[sel], b[sel]) for label,a,b in zip(
                ('gate', 'up', 'hidden', 'expert', 'down_fixed_iq_hidden', 'expert_bf16_boundaries'),
                (*ref, ref[3], ref_bf16[3]), (g, u, h, y, d, ybf))}
            target[kind]['gate_up_clamp_fraction'] = [float(np.mean(g[sel] > lim)),
                                                      float(np.mean(np.abs(u[sel]) > lim))]
    return evidence


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pack', type=Path, default=PACK)
    p.add_argument('--samples', type=Path, default=ROOT / '.scratch/T049')
    p.add_argument('--basalt-source', type=Path, default=BASALT)
    p.add_argument('--llama-header', type=Path, help='Optional third local IQ table cross-check (text only)')
    p.add_argument('--self-test', action='store_true', help='Verify synthetic packing fixtures without accessing the pack')
    args = p.parse_args()
    if not __debug__:
        p.error('Do not disable Python assertions; they include byte checks')
    if args.self_test:
        print(pack_checks())
    else:
        print(json.dumps(run(args.pack, args.samples, args.basalt_source, args.llama_header), indent=2, allow_nan=False))
