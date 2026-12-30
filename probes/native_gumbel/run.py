"""T170: NumPy only. Run from repository root as in reports/native-gumbel.md."""
from pathlib import Path
import json
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native_math'))
import protocol as p

SEEDS = (170, 171, 172)
STEPS = 220


def step(e, b):
    return np.exp2(e.astype(float) - (b - 2))


def mse(w, b):
    e = np.arange(-120, 121)
    s = step(e, b)[None, :, None]
    w = w.reshape(-1, 1, 16)
    cap = (1 << (b - 1)) - 1
    c = np.rint(w / s).clip(-cap, cap).astype(int)
    idx = ((c * s - w)**2).sum(-1).argmin(-1)
    return e[idx], c[np.arange(len(idx)), idx]


def roundtrip(e, c, b):
    # Logical (K, N//16) group order -> face, row, lane. Sign-magnitude, low lane first.
    sign = 1 << (b - 1)
    assert (abs(e) <= 120).all() and (abs(c) < sign).all()
    def faces(a):
        return a.reshape(2, 16, 2, -1).swapaxes(1, 2).ravel()
    raw = faces(abs(c) + sign * (c < 0)).reshape(-1, 8 // b)
    payload = (raw << (b * np.arange(8 // b))).sum(-1)
    page = np.concatenate((faces(e + 127), payload)).astype('uint8').tobytes()
    assert len(page) == 64 + 128*b
    exp = np.frombuffer(page[:64], np.uint8).astype(int) - 127
    assert (abs(exp) <= 120).all()
    byte = np.frombuffer(page[64:], np.uint8).astype(int)
    code = np.stack([(byte >> i) & (2*sign - 1) for i in range(0, 8, b)], -1)
    assert (code != sign).all()
    val = np.where(code < sign, code, sign - code).reshape(64, 16)
    q = np.empty((32, 32))
    for block, (i, j) in enumerate(((0, 0), (0, 16), (16, 0), (16, 16))):
        sl = slice(16*block, 16*(block+1))
        q[i:i+16, j:j+16] = np.ldexp(val[sl].astype(float), exp[sl, None] + 2 - b)
    assert np.array_equal(q.reshape(64, 16), c * step(e[:, None], b))
    return q


def choices(w, e0, b):
    e = (e0[:, None] + np.arange(-1, 2)).clip(-120, 120)
    s = step(e, b)[:, :, None]
    cap = (1 << (b - 1)) - 1
    u = (w.reshape(-1, 1, 16) / s).clip(-cap, cap)
    # Order rounded code first (even on half-grid ties); exact lanes stay fixed.
    c = np.stack((np.rint(u), np.floor(u) + np.ceil(u) - np.rint(u)), -1).astype(int)
    logits = [np.broadcast_to([0., 1., 0.], e.shape).copy(), -3 * abs(u[..., None] - c)]
    return logits, e, c, c * s[..., None]


def softmax(x):
    a = np.exp(x - x.max(-1, keepdims=True))
    return a / a.sum(-1, keepdims=True)


def relaxed(w, h, values, logits, noise, tau):
    a, r = [softmax((x + g) / tau) for x, g in zip(logits, noise)]
    m = (r * values).sum(-1)
    q = (a[..., None] * m).sum(1)
    d = q.reshape(w.shape) - w
    hd = h @ d
    t = (2 / tau) * hd.reshape(-1, 1, 16)
    da = a * (t * (m - q[:, None])).sum(-1)
    dr = (t * a[..., None])[..., None] * r * (values - m[..., None])
    return (d * hd).sum(), [da, dr]


def hard(logits, e, c, b):
    i = np.arange(len(e))
    j = logits[0].argmax(-1)
    k = logits[1][i, j].argmax(-1)
    selected = np.take_along_axis(c[i, j], k[..., None], -1)[..., 0]
    return roundtrip(e[i, j], selected, b)


def fit(w, h, b, e0, seed):
    x, e, c, v = choices(w, e0, b)
    rng = np.random.default_rng(seed)
    first, second = [0., 0.], [0., 0.]
    best = np.inf
    for n in range(1, STEPS+1):
        f = (n-1)/(STEPS-1)
        noise = [(1 - f) * rng.gumbel(size=z.shape) for z in x]
        _, grad = relaxed(w, h, v, x, noise, 1.2 * (.2 ** f))
        for i, g in enumerate(grad):
            first[i] = .9 * first[i] + .1 * g
            second[i] = .999 * second[i] + .001 * g*g
            x[i] -= .08 * (first[i] / (1-.9**n)) / (np.sqrt(second[i] / (1-.999**n)) + 1e-12)
        q = hard(x, e, c, b)
        loss = p.score(w, q, h)
        if loss < best:
            best, pick = loss, q
    return pick, q


def toy(b):
    # Two active groups, one nonzero lane each. All other lanes can be zero
    # independently, so exhaustive search reduces to all pairs of lane values.
    cap = (1 << (b-1)) - 1
    w = np.zeros((32, 32))
    w[:2, 0] = cap + .45
    e, c = mse(w, b)
    base = roundtrip(e, c, b)
    grid = np.unique(step(np.arange(-120, 121), b)[:, None] * np.arange(-cap, cap+1))
    err = grid - w[0, 0]
    h = np.eye(32)
    h[0, 1] = h[1, 0] = .85
    q, _ = fit(w, h, b, e, 170)
    for rho in (.85, 0., -.85):
        h[0, 1] = h[1, 0] = rho
        exact = (err[:, None]**2 + err**2 + 2*rho*err[:, None]*err).min()
        def sse(a):
            return np.sum((a-w)*(h @ (a-w)))
        print('toy', b, rho, exact, sse(base), sse(q))
        assert sse(q) >= exact - 1e-12
        if rho == 0:
            np.testing.assert_allclose(exact, sse(base))


def checks():
    rng = np.random.default_rng(170)
    for b in (2, 4):
        toy(b)
        w = rng.normal(size=(32, 32))
        x, _, _, v = choices(w, mse(w, b)[0], b)
        noise = [rng.gumbel(size=z.shape) for z in x]
        def fun():
            return relaxed(w, p.calibration(), v, x, noise, .73)
        _, grad = fun()
        for z, g in zip(x, grad):
            direction = rng.normal(size=z.shape)
            saved = z.copy()
            z[:] = saved + 1e-5*direction
            plus = fun()[0]
            z[:] = saved - 1e-5*direction
            minus = fun()[0]
            z[:] = saved
            fd = (plus-minus)/2e-5
            exact = (direction*g).sum()
            np.testing.assert_allclose(fd, exact, rtol=1e-7, atol=1e-8)
            print('directional', b, fd, exact)


def run():
    checks()
    results = {}
    h = p.calibration()
    for src in p.SOURCES:
        w = p.tile(src)
        for b in (2, 4):
            e, c = mse(w, b)
            pages = {'mse': roundtrip(e, c, b)}
            for seed in SEEDS:
                pages[f'best{seed}'], pages[f'end{seed}'] = fit(w, h, b, e, seed)
            pages['joint'] = min(pages.values(), key=lambda q: p.score(w, q, h))
            for method, q in pages.items():
                results.setdefault(method, {}).setdefault(str(b), {})[src[0]] = p.evaluate(w, q)
    out = p.ROOT / '.scratch/T170/results.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, allow_nan=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
