"""T179/A001. CPU only, run with -IB. No arrays or page payloads written."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native_sequential'))
from run import fit, hard_page, protocol


def tiles(source):
    role, name, n, k, wsha, ssha = source

    def verified(suffix, digest, width):
        raw = (protocol.ROOT / '.scratch/T133' / (name + '.' + suffix)).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('unverified T133 ' + role)
        return np.frombuffer(raw, dtype=np.uint8).reshape(n, width)

    weights = verified('weight', wsha, k // 2)
    scales = verified('scale', ssha, k // 32)
    for t in (1, 2, 3):
        rows = slice(32 * t, 32 * (t + 1))
        b = weights[rows, 16*t:16*(t+1)]
        scale = scales[rows, t:t+1].astype(np.int32)
        assert scale.max() < 255
        c = np.stack((b & 15, b >> 4), axis=-1).reshape(32, 32)
        m = np.array([0., .5, 1., 1.5, 2., 3., 4., 6.])[c & 7]
        yield f'{role}/{t}', np.ldexp(np.where(c < 8, m, -m), scale - 127).T.copy()


def moments():
    rng = np.random.Generator(np.random.PCG64(179))

    def population():
        u = rng.choice([-1., 1.], size=(32, 4))
        return .5 * np.eye(32) + .125 * (u @ u.T)

    matched = population()
    x = rng.standard_normal((128, 32)) @ np.linalg.cholesky(matched).T
    return {'train': x.T @ x / 128, 'population': matched,
            'redraw': population(), 'white': np.eye(32)}


def optimize(w, bits, g):
    baseline = fit(w, bits)
    base = hard_page(baseline, bits)
    _, e, c = baseline
    steps = np.repeat(np.ldexp(1., e - (bits - 2)), 16, axis=1)
    # The other endpoint of a half-step tie must itself be legal.
    limit = (1 << (bits - 1)) - 1
    alt = c + np.sign(w - base).astype(int)
    tied = (np.abs(w - base) == steps / 2) & (np.abs(alt) <= limit)
    assert np.all(c[tied] % 2 == 0)
    q = base.copy()
    codes = c.copy()
    off = g.copy()
    np.fill_diagonal(off, 0.)
    before = protocol.score(w, q, g)
    for _ in range(8):
        for k in range(32):
            # Diagonal term is constant. Columns are independent within k.
            cross = off[k] @ (q - w)
            change = tied[k] & ((q[k] - w[k]) * cross > 0.)
            codes[k, change] = (c[k] + alt[k] - codes[k])[change]
            q[k] = codes[k] * steps[k]
            after = protocol.score(w, q, g)
            assert after <= before
            before = after
    frozen = hard_page((q, e, codes), bits)
    np.testing.assert_array_equal((frozen - w)**2, (base - w)**2)
    assert np.all((frozen == base) | (tied & (codes == alt)))
    return {'rne': base, 'ties': frozen}, int(tied.sum())


def main():
    h = moments()
    result = {'2': {}, '4': {}}
    for source in protocol.SOURCES:
        for key, w in tiles(source):
            for bits in (2, 4):
                models, count = optimize(w, bits, h['train'])
                result[str(bits)][key] = {
                    'tie_fraction': count / w.size,
                    **{method: {label: protocol.score(w, q, g) for label, g in h.items()}
                       for method, q in models.items()}}
    path = protocol.ROOT / '.scratch/T179/results.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    for bits, rows in result.items():
        print(bits, 'tied lanes', sum(r['tie_fraction'] * 1024 for r in rows.values()))
        for method in models:
            print(method, *(round(np.mean([r[method][k] for r in rows.values()]), 9) for k in h))
        print('strict wins', *(sum(r['ties'][k] < r['rne'][k] for r in rows.values()) for k in h))


if __name__ == '__main__':
    main()
