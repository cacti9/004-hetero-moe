"""IQ1_S and QB2 preload payloads. Independent reimplementation, no upstream imports.

Only the released default expert setting (GSQ exponent search OFF) is modeled.
The two-dimensional matrix convention is [output row, input K].
"""
import ast
import hashlib
import math
import re
import struct

import numpy as np

CHUNK_K = 2048
LAYOUT = {'hot': (16, 64), 'cold': (4, 52)}
GRID_SHA256 = '07540ffc1aeaf6ad4d97e96b0fcc765aae39671d4ae4a27bbd0e796fde167c6a'


def cpu_grid(path):
    text = path.read_text()
    body = text.split('GGML_TABLE_BEGIN(uint64_t, iq1s_grid, NGRID_IQ1S)', 1)[1].split('GGML_TABLE_END()', 1)[0]
    words = [int(s, 16) for s in re.findall(r'0x[0-9a-fA-F]{16}', body)]
    grid = np.array(words, dtype='<u8').view(np.int8).reshape(2048, 8)
    if hashlib.sha256(grid.tobytes()).hexdigest() != GRID_SHA256:
        raise ValueError('Unexpected IQ1_S CPU codebook digest')
    return grid


def compact_grid(path):
    # Parse the literal only (no importing/compiling/evaluating upstream code).
    module = ast.parse(path.read_text())
    iq = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == 'IQ1_S')
    packed = bytes.fromhex(ast.literal_eval(next(n.value for n in iq.body
                          if isinstance(n, ast.Assign) and n.targets[0].id == 'grid_hex')).decode('ascii'))
    return [tuple(((word // (4 ** i)) % 4) - 1 for i in range(8))
            for (word,) in struct.iter_unpack('<H', packed)]


def decode_iq(raw, grid):
    b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 50)
    d = b[:, :2].copy().view('<f2').astype(np.float32)
    h = b[:, 34:].copy().view('<u2')
    scale = d * (1 + 2 * ((h >> 12) & 7))
    shift = np.where(h & 0x8000, np.float32(-.125), np.float32(.125))
    idx = b[:, 2:34].reshape(-1, 8, 4) | (((h[..., None] >> np.arange(0, 12, 3, dtype=np.uint16)) & 7) << 8)
    decoded = scale[..., None, None] * (grid[idx] + shift[..., None, None])
    return decoded.reshape(-1, 256)


def iq_scalar(block, grid):
    # Independent byte walk using the compact codebook and integer eighths.
    d, = struct.unpack_from('<e', block)
    out = []
    for group, (h,) in enumerate(struct.iter_unpack('<H', block[34:])):
        pages = h % 4096
        scale8 = d * (2 * ((h // 4096) % 8) + 1) / 8
        bias = -1 if h >= 32768 else 1
        for lo in block[2 + group*4:6 + group*4]:
            out.extend(scale8 * (8*v + bias) for v in grid[256*(pages % 8) + lo])
            pages //= 8
    return np.array(out, dtype=np.float32)


def exponents(v):
    return ((v.view(np.uint32) >> 23) & 255).astype(np.int32)


def tiles_of(strip):
    # [K tile, K column, output row], matching the C++ loop's group traversal.
    return np.ascontiguousarray(strip.reshape(16, -1, 16).transpose(1, 2, 0))


def bitpack2(q):
    return np.sum(q.reshape(len(q), -1, 4) << np.array([0, 2, 4, 6], dtype=np.uint8),
                  axis=-1, dtype=np.uint8)


def hot_encode(tiles):
    absw = np.abs(tiles)
    e = np.minimum(exponents(absw.max(axis=-1)), 254)
    e[e < 7] = 0
    hit = (e[..., None] != 0) & (absw >= np.ldexp(np.float32(1), e - 128).astype(np.float32)[..., None])
    q = np.where(hit, np.where(np.signbit(tiles), 3, 1), 0).astype(np.uint8)
    return e.astype(np.uint8), bitpack2(q)


def cold_encode(tiles):
    groups = tiles.reshape(-1, 4, 64)
    absw = np.abs(groups)
    # Sequential float32 additions in source order, *not* NumPy's pairwise sum.
    total = np.add.accumulate(absw, axis=-1)[..., -1]
    half = (np.float32(1.4) * (total * np.float32(1 / 64))) * np.float32(.5)
    keep = absw >= half[..., None]
    sa = np.add.accumulate(np.where(keep, absw, np.float32(0)), axis=-1)[..., -1]
    count = keep.sum(axis=-1, dtype=np.int32)
    alpha = np.maximum(sa / np.maximum(1, count).astype(np.float32), np.float32(1e-30))
    e = np.clip(exponents(alpha) + ((alpha.view(np.uint32) & 0x7fffff) >= 0x3504f3), 7, 254)
    e[absw.max(axis=-1) == 0] = 0
    thr = np.ldexp(np.float32(1), e - 128).astype(np.float32)[..., None]
    t = np.where(groups >= thr, 1, np.where(groups <= -thr, 2, 0)).astype(np.uint8).reshape(-1, 16, 16)
    rem = bitpack2(t[:, :, 15])
    codes = np.sum(t[:, :, :15].reshape(-1, 48, 5) * np.array([1, 3, 9, 27, 81], dtype=np.uint8),
                   axis=-1, dtype=np.uint8)
    return e.astype(np.uint8), np.concatenate((rem, codes), axis=1)


def pack_strip(strip, kind):
    if strip.ndim != 2 or strip.shape[0] != 16 or not strip.shape[1] or strip.shape[1] % 16 or strip.dtype != np.float32:
        raise ValueError('Expected one 16-row strip, K multiple of 16, float32')
    encode = hot_encode if kind == 'hot' else cold_encode
    out = bytearray()
    for k in range(0, strip.shape[1], CHUNK_K):
        e, p = encode(tiles_of(strip[:, k:k+CHUNK_K]))
        out.extend(e.tobytes())
        out.extend(p.tobytes())
    return bytes(out)


def unpack2(p):
    return ((p[..., None] >> np.array([0, 2, 4, 6], dtype=np.uint8)) & 3)


# Independent table for the reviewed BRISC byte-to-ten-bit lookup and rem code.
LUT = np.array([sum((0, 1, 3)[b//(3**i) % 3] << (2*i) for i in range(5))
                for b in range(243)], dtype=np.uint32)
REM_LUT = np.array([0, 1, 3, 0], dtype=np.uint32)


def unpack_strip(data, k, kind):
    em, pm = LAYOUT[kind]
    if len(data) != (em + pm) * k // 16:
        raise ValueError('Wrong packed strip length')
    out = np.empty((16, k), dtype=np.float32)
    expanded = bytearray()
    off = 0
    for k0 in range(0, k, CHUNK_K):
        cols = min(k - k0, CHUNK_K)
        n = cols // 16
        e = np.frombuffer(data, dtype=np.uint8, count=n*em, offset=off).reshape(n, em)
        p = np.frombuffer(data, dtype=np.uint8, count=n*pm, offset=off+n*em).reshape(n, pm)
        off += n * (em + pm)
        if kind == 'cold':
            rem = unpack2(p[:, :4]).reshape(n, 16)
            code = p[:, 4:].reshape(n, 16, 3)
            if np.any(code > 242) or np.any(rem == 3):
                raise ValueError('Invalid cold code')
            trits = (code[..., None] // np.array([1, 3, 9, 27, 81], dtype=np.uint8)) % 3
            signed = np.array([0, 1, -1], dtype=np.int8)
            q = signed[np.concatenate((trits.reshape(n, 16, 15), rem[..., None]), axis=-1)]
            e = e.repeat(4, axis=1)
            words = LUT[code]
            words = words[..., 0] | (words[..., 1] << 10) | (words[..., 2] << 20) | (REM_LUT[rem] << 30)
            expanded.extend(e.tobytes())
            expanded.extend(words.astype('<u4').tobytes())
        else:
            q2 = unpack2(p).reshape(n, 16, 16)
            if np.any(q2 == 2):
                raise ValueError('Unexpected hot code 2')
            q = np.array([0, 1, 0, -1], dtype=np.int8)[q2]
        scale = np.where(e, np.ldexp(np.float32(1), e.astype(np.int32) - 127), 0).astype(np.float32)
        out[:, k0:k0+cols] = (q * scale[..., None]).transpose(2, 0, 1).reshape(16, cols)
    return out, bytes(expanded)


def scalar_pack(strip, kind):
    """Byte oracle: scalar math/bit assembly without the production pack helpers."""
    f32 = np.float32
    out = bytearray()
    k = strip.shape[1]
    for start in range(0, k, CHUNK_K):
        meta, body = bytearray(), bytearray()
        for left in range(start, min(start + CHUNK_K, k), 16):
            cols = strip[:, left:left+16].T.tolist()
            if kind == 'hot':
                for col in cols:
                    vmax = max(map(abs, col))
                    e = math.frexp(vmax)[1] + 126 if vmax else 0
                    e = e if e >= 7 else 0
                    meta.append(e)
                    threshold = math.ldexp(1, e - 128)
                    word = sum((3 if v < 0 else 1) << (2*r) for r, v in enumerate(col)
                               if e and abs(v) >= threshold)
                    body.extend(word.to_bytes(4, 'little'))
            else:
                rem = 0
                codes = bytearray()
                for g in range(0, 16, 4):
                    mags = [abs(v) for col in cols[g:g+4] for v in col]
                    if max(mags):
                        initial = f32(f32(1.4) * f32(sum(map(f32, mags), f32(0)) / f32(64)))
                        chosen = [f32(v) for v in mags if v >= f32(initial * f32(.5))]
                        mean = f32(sum(chosen, f32(0)) / f32(len(chosen))) if chosen else initial
                        bits, = struct.unpack('<I', struct.pack('<f', max(mean, f32(1e-30))))
                        e = max(7, min(254, (bits >> 23) + (bits % (1 << 23) >= 0x3504f3)))
                    else:
                        e = 0
                    meta.append(e)
                    thr = math.ldexp(1, e - 128)
                    for c in range(g, g+4):
                        t = [0 if not e or abs(v) < thr else 1 if v >= 0 else 2 for v in cols[c]]
                        rem += t.pop() << (2*c)
                        for j in range(0, 15, 5):
                            codes.append(sum(v * (3**i) for i, v in enumerate(t[j:j+5])))
                body.extend(rem.to_bytes(4, 'little'))
                body.extend(codes)
        out.extend(meta)
        out.extend(body)
    return bytes(out)
