#!/usr/bin/env python3
"""Generate and verify deterministic K=32/64 fixtures; host-only, no device imports."""
import hashlib
import importlib.util
import struct
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
OUT = LAB / '.scratch/T011'
spec = importlib.util.spec_from_file_location('t007', LAB / 'probes/bfp2_host/run.py')
t007 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t007)

def bf(values):
    out = bytearray()
    for x in values:
        word = struct.unpack('<I', struct.pack('<f', x))[0]
        assert not word & 0xffff, f'not exactly BF16: {x}'
        out += struct.pack('<H', word >> 16)
    return bytes(out)

def values(raw):
    return [struct.unpack('<f', struct.pack('<I', x << 16))[0]
            for (x,) in struct.iter_unpack('<H', raw)]

def mat(a, b):
    return [sum(a[r*32+k]*b[k*32+c] for k in range(32))
            for r in range(32) for c in range(32)]

def add(x, y):
    return [a+b for a,b in zip(x,y)]

def diff(x,y):
    return sum(a != b for a,b in zip(x,y))

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    a=[]; w=[]; packed=[]; decoded=[]
    for t in range(2):
        # Integer inputs: exact BF16; every 16-element weight group contains ±1.
        aa=[(-1,0,1)[(r*7+k*3+(r*k)%7+t*(2*k+2))%3]
            for r in range(32) for k in range(32)]
        ww=[(-1,0,1)[(k*5+c*7+(k*c)%11+t*(2*c+1))%3]
            for k in range(32) for c in range(32)]
        p, predicted = t007.reference(ww, align=True)
        d = values(t007.decode(p))
        assert d == predicted == ww
        assert min(aa) == min(ww) == -1 and max(aa) == max(ww) == 1
        assert any(aa[r*32+c] != aa[c*32+r] for r in range(32) for c in range(32))
        assert any(ww[r*32+c] != ww[c*32+r] for r in range(32) for c in range(32))
        a.append(aa); w.append(ww); packed.append(p); decoded.append(d)
    assert packed[0] != packed[1] and a[0] != a[1]
    for kt in (1,2):
        d=OUT / f'k{kt*32}'; d.mkdir(exist_ok=True)
        parts=[mat(a[t], decoded[t]) for t in range(kt)]
        answer=parts[0] if kt == 1 else add(*parts)
        # Also sum original exactly representable weights, independently of packed decode.
        control=mat(a[0],w[0]) if kt == 1 else add(mat(a[0],w[0]),mat(a[1],w[1]))
        assert answer == control
        blobs={'activation.bf16':bf(sum(a[:kt], [])), 'weights.bfp2':b''.join(packed[:kt]),
               'control.bf16':bf(sum(decoded[:kt], [])), 'expected.bf16':bf(answer)}
        for name, data in blobs.items():
            path=d/name; path.write_bytes(data)
            print(f'{path.relative_to(LAB)} {len(data)} sha256={hashlib.sha256(data).hexdigest()}')
        print(f'K={kt*32}: output range [{min(answer)}, {max(answer)}], nonzero={sum(x != 0 for x in answer)}')
        if kt == 2:
            negatives={'drop tile 0':parts[1], 'drop tile 1':parts[0],
                       'swap B tiles':add(mat(a[0],decoded[1]),mat(a[1],decoded[0]))}
            for label,bad in negatives.items():
                n=diff(answer,bad); assert n > 0
                print(f'  negative {label}: {n}/1024 mismatches')

if __name__ == '__main__':
    main()
