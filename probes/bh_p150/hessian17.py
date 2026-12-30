"""CPU GSQ BFP4 packing and full-column GPTQ feedback.

The byte stream is row-strip-major, with 2048-column chunks in each strip;
within each chunk all column exponents precede the column-major nibble pairs.
"""
import numpy as np


def hessian(X, damp=.01):
    """Return upper Cholesky factor U of inv(X.T @ X + lambda I)."""
    X = np.asarray(X)
    if X.ndim != 2 or not X.shape[0] or not X.shape[1] or X.dtype != np.float32:
        raise ValueError("X must be a nonempty two-dimensional float32 array")
    if not np.isfinite(X).all() or not np.isfinite(damp) or damp < 0:
        raise ValueError("X and nonnegative damp must be finite")
    H = X.T @ X
    if not np.isfinite(H).all():
        raise ValueError("nonfinite Gram matrix")
    lam = float(damp) * float(np.mean(H.diagonal(), dtype=np.float64))
    H.flat[::H.shape[0] + 1] += lam
    if not np.isfinite(H).all():
        raise ValueError("nonfinite damped Gram matrix")
    # inv and cholesky use the complete k x k matrix, not per-block Hessians.
    inv = np.linalg.inv(H)
    del H
    U = np.linalg.cholesky(inv).T.copy()
    if not np.isfinite(U).all():
        raise ValueError("nonfinite inverse Cholesky factor")
    return U


def _gsq(values):
    """Quantize (groups, 16, columns), matching pack_strip_bfp4 GSQ."""
    av = np.abs(values)
    mx = av.max(axis=1)
    e0 = ((mx.view(np.uint32) >> 23) & 255).astype(np.int32)
    e0 = np.where(mx == 0, 0, np.clip(e0, 1, 254))
    active = e0 >= 7
    best_err = np.full(e0.shape, np.inf, dtype=np.float64)
    best_e = np.zeros(e0.shape, dtype=np.uint8)
    best_q = np.zeros(values.shape, dtype=np.uint8)
    signs = (values.view(np.uint32) >> 31).astype(np.uint8) << 3
    for delta in (-1, 0, 1):
        e = e0 + delta
        valid = active & (e >= 7) & (e <= 254)
        safe_e = np.clip(e, 7, 254)
        step = np.exp2((safe_e - 129).astype(np.float32))
        inv = np.exp2((129 - safe_e).astype(np.float32))
        m = np.minimum(np.floor(av * inv[:, None, :] + np.float32(.5)), 7).astype(np.uint8)
        d = av - m.astype(np.float32) * step[:, None, :]
        err = np.sum(d.astype(np.float64) ** 2, axis=1)
        better = valid & (err < best_err)
        best_err = np.where(better, err, best_err)
        best_e = np.where(better, e, best_e).astype(np.uint8)
        q = np.where(m != 0, m | signs, 0).astype(np.uint8)
        best_q = np.where(better[:, None, :], q, best_q)
    step = np.exp2((best_e.astype(np.int32) - 129).astype(np.float32))
    decoded = (best_q & 7).astype(np.float32) * step[:, None, :]
    decoded = np.where((best_q & 8) != 0, -decoded, decoded).astype(np.float32)
    return decoded, best_e, best_q


def quantize(W, U=None):
    """Return (float32 dequantized W, strip-major packed BFP4 bytes).

    W has shape (multiple of 16, k); k must be a multiple of 16. U is
    the upper Cholesky factor of the inverse damped Hessian. For GPTQ each
    column's error is propagated to every later column before quantization.
    """
    W = np.asarray(W)
    if W.ndim != 2 or not W.shape[0] or not W.shape[1] or W.shape[0] % 16 or W.shape[1] % 16 or W.dtype != np.float32:
        raise ValueError("W must be nonempty float32 with rows and columns multiples of 16")
    if not np.isfinite(W).all():
        raise ValueError("W must be finite")
    r, k = W.shape
    if U is not None:
        U = np.asarray(U)
        if U.shape != (k, k) or not np.issubdtype(U.dtype, np.floating) or not np.isfinite(U).all() or np.any(np.diag(U) <= 0) or np.any(np.tril(U, -1) != 0):
            raise ValueError("U must be a finite upper triangular k x k factor with positive diagonal")
    work = W.copy().reshape(r // 16, 16, k)
    out = np.empty_like(work)
    exps = np.empty((r // 16, k), dtype=np.uint8)
    codes = np.empty_like(work, dtype=np.uint8)
    if U is None:
        for start in range(0, k, 128):
            sl = slice(start, min(k, start + 128))
            out[:, :, sl], exps[:, sl], codes[:, :, sl] = _gsq(work[:, :, sl])
    else:
        # Defer the rectangular trailing update to one BLAS call. The factor
        # is global: no feedback is discarded at a panel boundary.
        for start in range(0, k, 128):
            end = min(k, start + 128)
            errors = np.empty((r // 16, 16, end - start), dtype=np.float32)
            for col in range(start, end):
                sl = slice(col, col + 1)
                if not np.isfinite(work[:, :, sl]).all():
                    raise ValueError("nonfinite values during feedback")
                q, e, c = _gsq(work[:, :, sl])
                out[:, :, sl], exps[:, sl], codes[:, :, sl] = q, e, c
                err = (work[:, :, col] - q[:, :, 0]) / U[col, col]
                if not np.isfinite(err).all():
                    raise ValueError("nonfinite feedback error")
                errors[:, :, col-start] = err
                work[:, :, col+1:end] -= err[:, :, None] * U[col, col+1:end]
            if end < k:
                work.reshape(r, k)[:, end:] -= errors.reshape(r, -1) @ U[start:end, end:]
    packed = bytearray()
    for group in range(r // 16):
        for start in range(0, k, 2048):
            end = min(start + 2048, k)
            packed.extend(exps[group, start:end].tobytes())
            c = codes[group, :, start:end].T
            packed.extend((c[:, 0::2] | (c[:, 1::2] << 4)).tobytes())
    return out.reshape(r, k), bytes(packed)
