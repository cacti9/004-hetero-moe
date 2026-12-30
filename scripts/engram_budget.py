"""Offline ISTA Engram geometry and decode sensitivity. No weights, traces or token IDs."""
import json
import struct
from pathlib import Path

scratch = Path(__file__).resolve().parents[1] / '.scratch'
header = (scratch / 'T049/header').read_bytes()
# T003 tools/model_file.py:34-35
count = struct.unpack_from('<I', header, 12)[0]
entries = [struct.unpack_from('<64sQQ32sB15s', header, 64 + i*128) for i in range(count)]
(section,) = [x for x in entries if x[0].rstrip(b'\0') == b'engram']
base, size = section[1:3]
meta = json.loads((scratch / 'T049/meta').read_bytes())
e = meta['engram']
assert section[4] == 0 and base % 4096 == 0
assert e['ple.layers'] == [1, 14] and e['ple.ngram_size'] == 4 and e['ple.heads_per_ngram'] == 8
assert e['type'] == 'IQ4_NL' and e['row_values'] == 256 and e['row_bytes'] == 144
assert e['rows'] * 144 == e['bytes'] == size
ends = e['ple.head_offsets'] + [e['rows']]
assert len(ends) == 49 and ends[0] == 0
assert [b-a for a,b in zip(ends,ends[1:])] == e['ple.head_vocab_sizes']
G = 2**30
print('base, bytes, GiB', base, size, size/G)
for i,layer in enumerate(e['ple.layers']):
    n = ends[(i+1)*24]-ends[i*24]
    print('layer, rows, GiB', layer, n, n*144/G)
    for kind in ['gate','kv']:
        print(meta['tensors'][f'blk.{layer}.engram_{kind}.weight'])
for capacity in [30,60]:
    for stride in [144,160,256,1024]:
        rows = capacity*G//stride
        heads = max(i for i,x in enumerate(ends) if x <= rows)
        print('GiB stride rows fraction whole_prefix_heads', capacity,stride,rows,rows/e['rows'],heads)
print('L1 per card GiB at 160 B',ends[24]*80/G)
s = json.loads((scratch / 'T073/summary.json').read_bytes())
w = s['windows']
positions = sum(int(k)*v for k,v in s['widths'].items())
assert positions == w + s['offered'] and sum(s['widths'].values()) == w
r = positions*48
print('windows positions rows index_B packed_B',w,positions,r,r*4,r*144)
splits = sum((144*i)%4096 + 144 > 4096 for i in range(256))
print('split fraction over period, illustrative cold page bytes, worst',splits/256,r*4096*(1+splits/256),r*8192)
# T073 trace-v2-device report pooled decode seconds. Sensitivity, not a PLE timer.
for speedup in [1.01,1.05]:
    print('speedup, required net us/window',speedup,168.199e6*(1-1/speedup)/w)
