"""Independent CPU-only T003 L0 router consistency check; no record output."""
import hashlib
import math
import os
from pathlib import Path
import stat
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / '.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
# Declared before inspecting any captured rows. Ambiguity is a rejection, never a pass.
TIE = 1e-5
WEIGHT_ATOL = 1e-7
WEIGHT_RTOL = 1e-4
SIZE = 241049124689
HEADER_HASH = '07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a'
INDEX_HASH = 'b07ca5d07b733595ef0b30a544a5f2ec6d921bb74e034824c70d088a5ba7395e'
META_HASH = '8a03640ef3154ea528e4b1989cc65c656bdb412124b511b5bd2a4d7108664dbf'
GATE_HASH = '705dc3071cb92d7452cfbd536f57a6b6ea7a657ddac68bbf471006211844c779'
BIAS_HASH = '7cc2d71eb39af331c32cf35fea8fcc84be5706a7188791eaa54df7cad5f43b0b'


def _read(fd, offset, length, digest):
    data = os.pread(fd, length, offset)
    if len(data) != length or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('pack validation failed')
    return data


def _load():
    fd = os.open(PACK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size != SIZE:
            raise ValueError('pack validation failed')
        _read(fd, 0, 65536, HEADER_HASH)
        _read(fd, 241044553728, 4570961, META_HASH)
        _read(fd, 457179136, 76499, INDEX_HASH)
        gate = _read(fd, 14731520, 3932160, GATE_HASH)
        bias = _read(fd, 14728448, 1536, BIAS_HASH)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('pack validation failed')
    finally:
        os.close(fd)
    # BF16 little-endian to exact FP64 values, expert-major; bias is F32.
    bits = np.frombuffer(gate, dtype='<u2').astype(np.uint32) << 16
    return bits.view(np.float32).astype(np.float64).reshape(384, 5120), np.frombuffer(bias, dtype='<f4').astype(np.float64)


def _validate(rows, gate, bias):
    if not isinstance(rows, (tuple, list)) or len(rows) not in (128, 1024):
        raise ValueError('invalid rows')
    max_error = 0.0
    min_gap = math.inf
    for position, row in enumerate(rows):
        try:
            ids, weights, x = row.ids, row.weights, row.x
            if (type(row.position) is not int or row.position != position or len(ids) != 6
                    or any(type(i) is not int or not 0 <= i < 384 for i in ids)
                    or len(set(ids)) != 6 or len(weights) != 6
                    or any(not math.isfinite(w) or w <= 0 for w in weights)
                    or abs(sum(weights) - 1.5) > 1e-5
                    or not isinstance(x, memoryview) or x.format != 'f' or x.ndim != 1
                    or len(x) != 5120 or not x.c_contiguous):
                raise ValueError
            a = np.asarray(x, dtype=np.float64)
            if not np.isfinite(a).all() or not np.any(a):
                raise ValueError
            # NumPy elementwise multiplication and reduction only: no threaded BLAS.
            logits = np.sum(gate * a, axis=1, dtype=np.float64)
            scores = np.sqrt(np.logaddexp(0.0, logits))
            ranked = np.argsort(-(scores + bias), kind='stable')
            biased = scores + bias
            gaps = biased[ranked[:6]] - biased[ranked[1:7]]
            gap = float(np.min(gaps))
            if not np.isfinite(scores).all() or gap <= TIE:
                raise ValueError
            if tuple(int(i) for i in ranked[:6]) != tuple(ids):
                raise ValueError
            expected = 1.5 * scores[ranked[:6]] / (float(np.sum(scores[ranked[:6]])) + 1e-20)
            err = np.abs(np.asarray(weights, dtype=np.float64) - expected)
            if not np.isfinite(expected).all() or np.any(err > WEIGHT_ATOL + WEIGHT_RTOL * np.abs(expected)):
                raise ValueError
            max_error = max(max_error, float(np.max(err)))
            min_gap = min(min_gap, gap)
        except (ValueError, TypeError, AttributeError, OverflowError, IndexError):
            raise ValueError('router validation failed') from None
    return {'rows': len(rows), 'max_weight_abs_error': max_error, 'min_selected_score_gap': min_gap}


def validate(rows):
    """Validate 128 or 1024 sequential decoded rows; return aggregate stats only."""
    gate, bias = _load()
    return _validate(rows, gate, bias)
