"""T070 failure arithmetic only; not a decoder. Do not accept or export partial traces."""
import collections
import hashlib
import json
import struct
from pathlib import Path

base = Path(__file__).resolve().parents[2] / '.scratch/T070/on'
raw = (base / 'trace/ista-v1.bin').read_bytes()
if hashlib.sha256(raw).hexdigest() != '63f64af5d73624e2f4e13cf6693d1ad05977aef2af5cdd6db67efaa13ece794e':
    raise ValueError('not the original T070 rejected trace')
magic, size, n, cap, rejected, check, reserved = struct.unpack_from('<8s6I', raw)
assert magic == b'ISTA067\0' and size == 256 and 0 < n < cap and not reserved and rejected
assert len(raw) == 40 + n*size and raw[-8:] == b'END067\r\n'
f = 2166136261
for byte in memoryview(raw)[32:-8]:
    f = ((f ^ byte) * 16777619) & 0xffffffff
assert f == check
meta = struct.Struct('<13QH6B')  # no group reads
shape = collections.Counter()
marked = []
for i in range(n):
    w, a, e, l, t, groups, flags = meta.unpack_from(raw, 32+i*size)[13:]
    assert (w, l) == divmod(i, 40) and 1 <= t <= 6 and 6 <= groups <= 6*t
    if l == 0:
        rows = t
        shape[rows] += 1
    assert rows == t
    if e:
        assert l == 39
        marked.append(w)
assert marked == list(range(5))
print('REJECTED v1, records:', n, 'rejections:', rejected, 'windows with emission markers:', len(marked))
print('retained width frequencies:', dict(sorted(shape.items())))
windows = offers = 0
for run in ['first', 'second']:
    info, = [d['server_timings'] for d in map(json.loads, (base/(run+'.jsonl')).read_text().splitlines()) if d['kind']=='stream']
    windows += info['decode_windows']
    offers += info['draft_n']
    print(run, 'windows, offered, accepted, generated:', info['decode_windows'],
          info['draft_n'], info['draft_n_accepted'], info['predicted_n'])
missing = windows - sum(shape.values())
gap = offers - sum((t-1)*f for t,f in shape.items())
assert missing*40 == rejected and 6*missing <= gap <= 7*missing
print('missing windows:', missing, 'missing offers:', gap, 'conditional T7/T8:', 7*missing-gap, gap-6*missing)
print('FAIL: missing windows, no performance or placement analysis valid')
