"""T169/T170: same immutable 3 private FP4 tiles, no captured activations.
Run with -IB. No persistence of arrays. Frozen before comparing methods.
"""
from pathlib import Path
import hashlib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
# Label, physical matrix, N, K, weight and scale hashes (T133).
SOURCES = [
    ('gate', 'w1', 2304, 5120, '2705331f29b3390271162614bcb648752133d1fb1cf99006e083a5ae4244754d',
     '2a1819c47f8ac8838d25f05c213377d87eff97deb0655bd73d90e7031a4e2942'),
    ('up', 'w3', 2304, 5120, '11ee277097b65e23ed159a906c09af0d9f0287aee44be6281d3b10522be74811',
     '7a70926424f963e799b6222818975cf7e5b12df5d180f40669ef4bca5846f852'),
    ('down', 'w2', 5120, 2304, '4876a5ac180aad5d6a83057a378d26843512dae7c9e8e6741f3b977f459207ef',
     '494750f635f3556c92ca7db6e37219113f20875a74245b2635be25eccea3e0ce'),
]


def tile(source):
    role, name, n, k, wsha, ssha = source
    def read(suffix, digest, width):
        raw = (ROOT / '.scratch/T133' / (name + '.' + suffix)).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('unverified T133 ' + role)
        return np.frombuffer(raw, dtype=np.uint8).reshape(n, width)
    b = read('weight', wsha, k // 2)[:32, :16]
    scale = read('scale', ssha, k // 32)[:32, :1].astype(np.int32)
    if not (119 <= scale.min() <= scale.max() <= 123):
        raise ValueError('unexpected scale')
    codes = np.stack((b & 15, b >> 4), axis=-1).reshape(32, 32)
    m = np.array([0., .5, 1., 1.5, 2., 3., 4., 6.])[codes & 7]
    return np.ldexp(np.where(codes < 8, m, -m), scale - 127).T.copy()


def moment(rho):
    # Population covariance for unit-variance AR(1) along K.
    idx = np.arange(32)
    return rho ** np.abs(idx[:, None] - idx[None, :])


def calibration():
    rng = np.random.Generator(np.random.PCG64(169170))
    x = rng.standard_normal((128, 32)) @ np.linalg.cholesky(moment(.85)).T
    return x.T @ x / len(x)


def score(w, q, h):
    d = q - w
    return float(np.sum(d * (h @ d)) / np.sum(w * (h @ w)))


def evaluate(w, q):
    # Squared relative output error as a fraction; no additional regularizer.
    return {name: score(w, q, h) for name, h in (
        ('train', calibration()), ('same', moment(.85)),
        ('white', moment(0.)), ('shift', moment(-.85)))}


if __name__ == '__main__':
    for src in SOURCES:
        w = tile(src)
        assert np.isfinite(w).all() and w.shape == (32, 32)
        assert all(v == 1 for v in evaluate(w, np.zeros_like(w)).values())
        print(src[0], hashlib.sha256(w.astype('<f8').tobytes()).hexdigest())
