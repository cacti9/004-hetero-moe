"""T169/A001 CPU-only. Run with -IB; only aggregate scores leave memory."""
import itertools
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native_math'))
import protocol


EXP = np.arange(-120, 121)


def project(target, bits, incumbent=None):
    # 16 adjacent N lanes share one exponent. argmin takes the first tie.
    limit = (1 << (bits - 1)) - 1
    steps = np.ldexp(1., EXP[:, None] - (bits - 2))
    codes = np.clip(np.rint(target / steps), -limit, limit)
    grid = codes * steps
    error = np.sum((grid - target)**2, axis=1)
    i = np.argmin(error)
    if incumbent is not None and np.sum((incumbent - target)**2) <= error[i]:
        return None
    return grid[i], EXP[i], codes[i].astype(int)


def fit(w, bits, g=None):
    q = np.empty_like(w)
    exponents = np.empty((len(w), w.shape[1] // 16), dtype=int)
    codes = np.empty(w.shape, dtype=int)
    for k, j in np.ndindex(exponents.shape):
        a = k, slice(j * 16, j * 16 + 16)
        q[a], exponents[k, j], codes[a] = project(w[a], bits)
    if g is not None:
        off = g.copy()
        np.fill_diagonal(off, 0.)

        def loss():
            d = q - w
            return np.sum(d * (g @ d))

        prev = loss()
        for _ in range(8):
            for k, j in np.ndindex(exponents.shape):
                if g[k, k] == 0:
                    continue
                cols = slice(j * 16, j * 16 + 16)
                t = w[k, cols] - off[k] @ (q[:, cols] - w[:, cols]) / g[k, k]
                update = project(t, bits, q[k, cols])
                if update is not None:
                    q[k, cols], exponents[k, j], codes[k, cols] = update
                    now = loss()
                    assert now <= prev
                    prev = now
    return q, exponents, codes


def hard_page(fitted, bits):
    q, e, c = fitted
    # Face-major TL, TR, BL, BR; low bits first within each byte.
    headers = (e.reshape(2, 16, 2).transpose(0, 2, 1) + 127).astype('u1')
    sign = 1 << (bits - 1)
    sm = np.abs(c) | ((c < 0) * sign)
    lanes = sm.reshape(2, 16, 2, 16).transpose(0, 2, 1, 3)
    shifts = bits * np.arange(8 // bits)
    body = (lanes.reshape(-1, len(shifts)) << shifts).sum(axis=1)
    page = headers.tobytes() + body.astype('u1').tobytes()
    assert len(page) == {2: 320, 4: 576}[bits]
    out = np.empty((32, 32))
    for k, n in np.ndindex(out.shape):
        group = 32 * (k // 16) + 16 * (n // 16) + k % 16
        offset, shift = divmod((16 * group + n % 16) * bits, 8)
        lane = (page[64 + offset] >> shift) & (2 * sign - 1)
        assert lane != sign  # no negative zero
        code = -(lane - sign) if lane & sign else lane
        out[k, n] = np.ldexp(float(code), page[group] - 127 - (bits - 2))
    np.testing.assert_array_equal(out, q)
    return out


def toy(bits):
    # Duplicate the anchor to break the BFP2 half-step exponent tie.
    # Zeroing inactive columns cannot increase cost.
    anchor = {2: 1., 4: 6.}[bits]
    w = np.zeros((2, 16))
    w[:, :3] = [anchor, .5, anchor]
    g = np.array([[1., .9], [.9, 1.]])
    base = fit(w, bits)[0]
    seq = fit(w, bits, g)[0]
    assert np.all(base[:, 1] == 0) and tuple(seq[:, 1]) == (1., 0.)

    def cost(q, h):
        return np.sum((q - w) * (h @ (q - w)))

    # Exhaust all legal hard pairs, pruning only by lambda_min * row SSE.
    limit = (1 << (bits - 1)) - 1
    triples = np.array(list(itertools.product(range(-limit, limit + 1), repeat=3)))
    rows = np.ldexp(triples, EXP[:, None, None] - (bits - 2)).reshape(-1, 3)
    d = rows - w[0, :3]
    keep = .1 * np.sum(d**2, axis=1) <= cost(seq, g) + 1e-12
    choices = np.unique(d[keep], axis=0)
    optimum = min(np.sum(x*x + y*y + 1.8*x*y) for x, y in itertools.product(choices, repeat=2))
    np.testing.assert_allclose([optimum, cost(seq, g), cost(base, g)], [.05, .05, .95])
    shift = 2 * np.eye(2) - g
    np.testing.assert_allclose([cost(base, shift), cost(seq, shift)], [.05, .95])


def main():
    h = protocol.calibration()
    methods = {'mse': None, 'sequential': h, 'ridge': h + .25 * np.eye(32)}
    results = {name: {'2': {}, '4': {}} for name in methods}
    for bits in (2, 4):
        toy(bits)
        for source in protocol.SOURCES:
            w = protocol.tile(source)
            frozen = {name: hard_page(fit(w, bits, g), bits) for name, g in methods.items()}
            diagonal = fit(w, bits, np.diag(np.arange(32.)))[0]
            np.testing.assert_array_equal(diagonal, frozen['mse'])
            for name, q in frozen.items():
                results[name][str(bits)][source[0]] = protocol.evaluate(w, q)
    path = protocol.ROOT / '.scratch/T169/results.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(results, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
