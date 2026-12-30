#!/usr/bin/env python3
"""T018: exhaustive CPU projection-format sweep using the existing T016 packer."""

import hashlib
import itertools
import json
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '.scratch/T018'
T014 = ROOT / '.scratch/T014'
T016 = ROOT / '.scratch/T016'
METAL = Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')
METAL_PIN = 'cbd2992f8c73d2f440aa67626cb841eb1510b814'
BINARY_HASH = 'b96c835dca493742d8f8cec44d33116e436ea0feebef2c904ad9a2906c7427d7'
SAMPLE_HASH = '91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b0b5d9f1877162fdbb3fb60c'
META_HASH = '74ccb124f701d5a7f4e1e8974c04def8c8decaa637c20e067a00e9af957484d2'
CODEBOOK = 'c089b4eb'
PROJECTIONS = ('gate', 'up', 'down')
CONFIGS = list(itertools.product((2, 4), repeat=3))
SEEDS = {'t016': (42, 16), 'heldout': (20261224, 64)}
SCALES = {'nominal': 1, 'stress': 16}

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'scripts'))
import capacity as cap
import stq_fetch as sf


def sha(data):
    return hashlib.sha256(data).hexdigest()


def key(bits):
    return ''.join(map(str, bits))


def pack_unpack(weights, label, bits, scratch):
    k, n = weights.shape
    assert k % 32 == n % 32 == 0
    tiles = weights.reshape(k // 32, 32, n // 32, 32).transpose(0, 2, 1, 3)
    inp = scratch / 'input.f32'
    np.ascontiguousarray(tiles, dtype='<f4').tofile(inp)
    prefix = scratch / f'{label}-{bits}'
    # Match T016's host-only environment. No physical device nodes, network,
    # or writable filesystem mounts outside this T018 temporary directory.
    desc = METAL / 'tt_metal/third_party/tt-cluster-descriptors/blackhole/p100_cluster_desc/p100_cluster_desc.yaml'
    subprocess.run([
        '/usr/bin/bwrap', '--die-with-parent', '--unshare-net', '--ro-bind', '/', '/',
        '--dev', '/dev', '--proc', '/proc', '--bind', str(scratch), str(scratch),
        '--chdir', str(scratch), '--clearenv', '--setenv', 'PATH', '/usr/bin:/bin',
        '--setenv', 'HOME', str(scratch), '--setenv', 'TMPDIR', str(scratch),
        '--setenv', 'XDG_CACHE_HOME', str(scratch), '--setenv', 'TT_METAL_CACHE', str(scratch),
        '--setenv', 'TT_METAL_RUNTIME_ROOT', str(METAL), '--setenv',
        'TT_METAL_MOCK_CLUSTER_DESC_PATH', str(desc), '--', str(T016 / 'metal'),
        str(inp), str(prefix), str(bits),
    ], check=True)
    packed = prefix.with_suffix('.packed')
    unpacked = prefix.with_suffix('.f32')
    storage = packed.stat().st_size
    assert storage == k * n // 1024 * {2: 320, 4: 576}[bits]
    assert unpacked.stat().st_size == k * n * 4
    mat = np.fromfile(unpacked, dtype='<f4').reshape(k // 32, n // 32, 32, 32)
    result = mat.transpose(0, 2, 1, 3).reshape(k, n)
    inp.unlink()
    packed.unlink()
    unpacked.unlink()
    return result, storage


def load_weights(scratch):
    assert sha((T016 / 'metal').read_bytes()) == BINARY_HASH
    metal_head = subprocess.check_output(
        ['git', '--no-optional-locks', '-C', str(METAL), 'rev-parse', 'HEAD'], text=True).strip()
    assert metal_head == METAL_PIN
    sf.load_tools(True)
    import stq

    assert stq.digest_of(*[stq.table('pair1-w16-v1')[i] for i in (0, 2, 3)]) == CODEBOOK
    raw = (T014 / 'expert-L000-E000.bin').read_bytes()
    meta = (T014 / 'meta.json').read_bytes()
    sample = json.loads((T014 / 'sample.json').read_text())
    oracle = json.loads((T016 / 'results.json').read_text())
    assert sha(raw) == sample['sha256'] == SAMPLE_HASH and sha(meta) == META_HASH
    limit = json.loads(meta)['geometry']['swiglu_clamp_exp'][0]
    assert limit == 10
    e, f = sample['embedding'], sample['expert_ff']
    sizes = sample['trellis_bytes']
    at, vec = 0, sum(sizes)
    weights, storage, hashes = {}, {}, {}
    for label, k, n, rate, window, size in zip(
        PROJECTIONS, (e, e, f), (f, f, e), sample['rates_n'], sample['windows'], sizes, strict=True,
    ):
        pm = np.frombuffer(raw, '<u2', count=size // 2, offset=at).reshape(n // 32, k // 16, 2, rate)
        su = np.frombuffer(raw, '<f2', count=k, offset=vec)
        sv = np.frombuffer(raw, '<f2', count=n, offset=vec + 2 * k)
        at += size
        vec += 2 * (k + n)
        w = stq.weight(stq.pair_major_to_pack(pm, k // 16, n // 16, rate), su, sv, rate, window=window)
        h = sha(w.astype('<f8', copy=False).tobytes())
        expected = next(c['float64_le_sha256'] for c in sample['matrix_checks'] if c['matrix'] == label)
        assert h == expected == oracle['weights'][label]['sha256_float64'] and w.shape == (k, n)
        weights[label] = {0: w.astype(np.float32)}
        hashes[label] = h
        del w
        storage[label] = {}
        for bits in (2, 4):
            q, size = pack_unpack(weights[label][0], label, bits, scratch)
            weights[label][bits] = q
            storage[label][bits] = size
    assert at == sum(sizes) and vec == len(raw)
    identity = {
        'source_sha256': SAMPLE_HASH, 'meta_sha256': META_HASH, 'source_bytes': len(raw),
        'trellis_bytes': sum(sizes), 'embedding': e, 'expert_ff': f, 'swiglu_clamp_exp': limit,
        'codebook_digest': CODEBOOK, 'basalt_rev': sf.BASALT_REV, 'metalium_rev': METAL_PIN,
        't016_packer_sha256': BINARY_HASH, 'float64_decode_sha256': hashes,
    }
    return weights, storage, identity, oracle


def compare(reference, candidate):
    a = reference.astype(np.float64).ravel()
    b = candidate.astype(np.float64).ravel()
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    assert np.isfinite(na) and np.isfinite(nb) and min(na, nb) > 0
    return {'relative_l2': float(np.linalg.norm(b - a) / na), 'cosine': float(a @ b / (na * nb))}


def sweep(weights, identity, oracle):
    limit = identity['swiglu_clamp_exp']

    def hidden(gate, up):
        g = np.minimum(gate, limit)
        u = np.clip(up, -limit, limit)
        return (g / (1 + np.exp(-np.clip(g, -80, 80)))) * u

    runs = {}
    for cohort, (seed, rows) in SEEDS.items():
        x = np.random.default_rng(seed).standard_normal((rows, identity['embedding']), dtype=np.float32)
        run = {'seed': seed, 'rows': rows, 'unit_input_sha256_f32le': sha(x.astype('<f4').tobytes()), 'cases': {}}
        runs[cohort] = run
        for case, scale in SCALES.items():
            xx = x * scale
            gate, up = ({b: xx @ m for b, m in weights[p].items()} for p in ('gate', 'up'))
            ref = hidden(gate[0], up[0]) @ weights['down'][0]
            cases = run['cases'][case] = {'input_scale': scale, 'formats': {}, 'pre_clamp_fraction': {
                'gate_gt_10': {b: float(np.mean(v > limit)) for b, v in gate.items()},
                'up_abs_gt_10': {b: float(np.mean(np.abs(v) > limit)) for b, v in up.items()},
            }}
            for g, u in itertools.product((2, 4), repeat=2):
                h = hidden(gate[g], up[u])
                for d in (2, 4):
                    cases['formats'][key((g, u, d))] = compare(ref, h @ weights['down'][d])
            if cohort == 't016':
                assert seed == oracle['seed']
                for b in ('2', '4'):
                    previous = oracle['runs'][str(float(scale))]['formats'][b]['expert_all']
                    for metric, expected in previous.items():
                        assert abs(cases['formats'][b * 3][metric] - expected) < 1e-6, (case, b, metric)
    return runs


def budget(storage, identity):
    a, _ = cap.args()  # Default T005 inputs; only fixed 1.75 bpw, 1/8 full contexts below.
    assert a.peer_layers == [20, 20] and a.peer_placement == 'uniform'
    assert (a.hidden, a.ffn) == (identity['embedding'], identity['expert_ff'])
    total = a.layers * a.experts_per_layer
    bpw, loaded_gib = a.packs[0]
    assert bpw == Fraction(7, 4)
    src = a.hidden * a.ffn * 3 * bpw / 8
    assert src.denominator == 1
    src = int(src)
    dense = loaded_gib * cap.GIB - total * src
    formats = {}
    for bits in CONFIGS:
        payload = sum(storage[p][b] for p, b in zip(PROJECTIONS, bits, strict=True))
        stride, counts, tt_slack = cap.peer_plan(a, payload)
        formats[key(bits)] = {
            'tt_payload_bytes_per_expert': payload, 'tt_stride_bytes_per_expert': stride,
            'tt_mib_per_expert': payload / cap.MIB, 'tt_slots_per_layer': counts[0] // a.peer_layers[0],
            'tt_experts_per_card': list(map(int, counts)), 'tt_slack_gib_per_card': [float(s / cap.GIB) for s in tt_slack],
            'exclusive_moves': int(sum(counts)), 'contexts': {},
        }
    contexts = {}
    for requests in (1, 8):
        kv = requests * (a.tokens * 920 + a.kv_fixed_mib * cap.MIB)
        index = requests * (a.tokens + 1) * a.index_bytes_per_token
        contexts[requests] = {'tokens_per_request': a.tokens, 'kv_bytes': kv, 'index_bytes': index}
        for fmt in formats.values():
            cn, hn, hs, cs, min_moves = cap.place(a, total, src, dense, fmt['exclusive_moves'], kv, index, True)
            fmt['contexts'][requests] = {
                'host_margin_gib': float(hs / cap.GIB), 'cuda_margin_gib': float(cs / cap.GIB),
                'cuda_experts': int(cn), 'host_experts_required': int(hn), 'min_exclusive_moves': int(min_moves),
                'eligible': hs >= 0 and cs >= 0 and min(fmt['tt_slack_gib_per_card']) >= 0,
            }
    # Capacity endpoint regression against the published T005 table (3 decimal places).
    for k, expected in {'222': (10.532, 8.621), '444': (-8.214, -10.124)}.items():
        for requests, margin in zip((1, 8), expected, strict=True):
            assert round(formats[k]['contexts'][requests]['host_margin_gib'], 3) == margin
    return {'modeled_pack_avg_bpw': float(bpw), 'source_bytes_per_expert': src,
            'loaded_pack_gib': float(loaded_gib), 'non_routed_residual_gib': float(dense / cap.GIB),
            'contexts': contexts, 'formats': formats}


def summarize(runs, ledger):
    table = [
        'Assignments are in gate/up/down order. Fidelity cells are relative L2 / cosine; host margins are GiB.', '',
        '| Format | MiB/expert | TT slots/layer | Host 1 full | Host 8 full | Seed 42 nominal | Seed 42 stress | Held-out nominal | Held-out stress |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for k, entry in sorted(ledger['formats'].items(), key=lambda item: (item[1]['tt_mib_per_expert'], item[0])):
        margins = [entry['contexts'][n]['host_margin_gib'] for n in (1, 8)]
        scores = [group['cases'][c]['formats'][k] for group in runs.values() for c in SCALES]
        fields = [k, f"{entry['tt_mib_per_expert']:.4f}", str(entry['tt_slots_per_layer']),
                  *(f'{m:+.3f}' for m in margins),
                  *(f"{s['relative_l2']:.5f} / {s['cosine']:.5f}" for s in scores)]
        table.append('| ' + ' | '.join(fields) + ' |')
    winners = {}
    for n in (1, 8):
        eligible = [k for k, e in ledger['formats'].items() if e['contexts'][n]['eligible']]
        winners[n] = {'eligible': eligible, 'observed_best': {}}
        for group, run in runs.items():
            winners[n]['observed_best'][group] = {}
            for case, c in run['cases'].items():
                scores = c['formats']
                winners[n]['observed_best'][group][case] = {
                    'min_relative_l2': min(eligible, key=lambda k: scores[k]['relative_l2']),
                    'max_cosine': max(eligible, key=lambda k: scores[k]['cosine']),
                }
    return '\n'.join(table) + '\n', winners


def main():
    if len(sys.argv) != 1:
        raise SystemExit('usage: python -B probes/stq_mix/run.py (fixed T005 defaults)')
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='metal-', dir=OUT) as scratch:
        weights, storage, identity, oracle = load_weights(Path(scratch))
    runs = sweep(weights, identity, oracle)
    ledger = budget(storage, identity)
    table, winners = summarize(runs, ledger)
    results = {'projection_order': PROJECTIONS, 'numpy_version': np.__version__, 'identity': identity,
               'projection_packed_bytes': storage, 'runs': runs, 'capacity': ledger, 'winners': winners,
               'checks': ['T014 float64 decode hashes', 'T016 222 and 444 full-expert endpoints',
                          'T005 222 and 444 host margin endpoints']}
    (OUT / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
    (OUT / 'table.md').write_text(table)
    print(table, end='')
    print(json.dumps(winners, indent=2))


if __name__ == '__main__':
    main()
