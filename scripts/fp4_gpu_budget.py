"""T149: metadata-only payload sensitivity; synthetic official->ggml block check."""
from hashlib import sha256
from math import ldexp
from pathlib import Path

LAYOUT = Path(__file__).resolve().parents[1] / '.scratch/T049/experts.layout'
PIN = '3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b'
N = 5120 * 2304
MX = 3 * (N // 32) * 17
GIB = 1 << 30


def sizes():
    data = LAYOUT.read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError('not T049 layout')
    result = []
    end = 0
    for line in data.decode('ascii').splitlines()[1:]:
        layer, _, _, off, size = map(int, line.split())
        assert layer == len(result) and off == end and size % 256 == 0
        end += 384 * size
        result.append(size)
    assert len(result) == 40 and end == 114874122240
    return result


def repack(codes, e):
    if e not in range(255) or len(codes) != 16:
        raise ValueError('invalid block')
    q = [c >> s & 15 for c in codes for s in (0, 4)]
    return bytes([e] + [q[j] | q[j+16] << 4 for j in range(16)])


def synthetic_check():
    mag = (0, .5, 1, 1.5, 2, 3, 4, 6)
    table = (0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12)
    for e in range(255):
        for p in range(32):
            for code in range(16):
                raw = bytearray(16)
                raw[p//2] = code << (4 * (p % 2))
                b = repack(raw, e)
                expected = bytearray(17)
                expected[0] = e
                expected[1+p%16] = code << (4 * (p//16))
                assert b == expected
                assert ldexp(table[code], b[0]-128) == ldexp(mag[code%8] * (-1 if code >= 8 else 1), e-127)
    try:
        repack(bytes(16), 255)
    except ValueError:
        return
    raise AssertionError('accepted NaN scale')


def main():
    if not __debug__:
        raise RuntimeError('checks require asserts')
    synthetic_check()
    iq = sizes()
    slot, mx = sum(iq), MX * len(iq)
    print('synthetic PASS; IQ range, slot, MX expert, slot:', min(iq), max(iq), slot, MX, mx)
    print('56 slots GiB, 25 copies GiB, full MX GiB:', *(round(b/GIB, 4) for b in (56*slot, 25*slot, 384*mx)))
    print('k/layer MX_GiB net_replacement_GiB IQ_remaining total_hot extra_IQ_lost add_only_copies_left')
    for k in (1, 2, 4, 8, 10, 12, 16, 20, 22):
        keep = (56*slot-k*mx)//slot
        print(k, f'{k*mx/GIB:.4f}', f'{k*(mx-slot)/GIB:.4f}', keep, keep+k, 56-keep-k, keep-31)
    for name, expert in [('MX', MX), ('16-bit', 6*N), ('32-bit', 12*N)]:
        print(name, 'bytes/expert, max/layer within copies, within 56:', expert,
              *(n*slot//(40*expert) for n in (25, 56)))
    print('k=1 net extra IQ lost in isolated per-layer budgets:',
          sorted({(MX - s + s - 1)//s for s in iq}))


if __name__ == '__main__':
    main()
