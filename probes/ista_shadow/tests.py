"""T094 host-only differential integration and structural negatives."""
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as a
from analyze import v2

path = Path('good/ista-shadow.bin')
base = path.read_bytes()
assert path.stat().st_mode & 0o777 == 0o600
assert len(base) == 32 + 120*(312+104) + 8
rep = a.summarize(*a.load(path))
assert rep['validated'] == dict(visits=120, groups=2400, mapped=40, blobs=160,
                                bytes=4*299151360, vacancies=40, victims=120)
t = rep['test_refill145']
assert t['visits'] == 80 and t['complete'] == t['adjacent_pairs'] == 40
assert t['fit_2'] == 40 and not t.get('fit_1') and t['complete_rows'] == 80
assert t['arrival_next_main'] == t['arrival_next_ram'] == t['victim_next_mapped'] == 40
assert t['claimed'] == t['threshold'] == t['mapped_veto'] == 40 and t['uses'] == 80
assert t['complete_bytes'] == 2*299151360 and t['complete_groups'] == 80
assert t['prior_arrivals'] == t['prior_victims'] == 80 and t['last_without_successor'] == 0

negative = 0
def reject(file, timings=()):
    global negative
    try:
        a.summarize(*a.load(file),timings)
    except (ValueError,OSError):
        negative += 1
        return
    raise AssertionError('accepted an invalid fixture')

reject('bad/ista-shadow.bin')  # actual blob disagreed with pre-read size
os.symlink(path, 'linked')
reject('linked')
os.link(path, 'hard')
reject('hard')
os.unlink('hard')
mut = Path('tamper')
mut.write_bytes(base)
mut.chmod(0o640)
reject(mut)
mut.chmod(0o600)
for blob in [base[:-1], base+b'\0', base[:12], b'', base[:55]+bytes([base[55]^1])+base[56:]]:
    mut.write_bytes(blob)
    reject(mut)
for ix in (0,8,12,16,20,24,28,-1):
    broken = bytearray(base)
    broken[ix] ^= 1
    mut.write_bytes(broken)
    reject(mut)

# Recompute checksums to force semantic checks independently of wire integrity.
def commit(b):
    h = list(v2.HEADER.unpack_from(b))
    h[5] = v2.checksum(b[32:-8])
    v2.HEADER.pack_into(b,0,*h)
    mut.write_bytes(b)
    reject(mut)

for visit, field, value in [(0,0,2),(0,1,1),(0,2,4),(0,3,1),(0,4,1),(0,5,1),
                            (0,6,0),(0,11,1),(0,12,1),(0,13,0),(0,14,0),
                            (40,2,0),(40,3,0),(80,1,0),(80,11,7188480)]:
    broken = bytearray(base)
    at = 32 + 120*312 + visit*a.EXTRA.size
    fields = list(a.EXTRA.unpack_from(base,at))
    assert fields[field] != value
    fields[field] = value
    a.EXTRA.pack_into(broken,at,*fields)
    commit(broken)
for off in (108,109,110,111,113,115):  # high ID byte: a changed low byte alone can be valid
    broken = bytearray(base)
    broken[32+off] = 255
    commit(broken)

# v2 per-request timing reconciliation remains mandatory before performance use.
times = []
for i, offers in enumerate((7,1),1):
    f = Path(f'stream{i}.jsonl')
    times.append(f)
    f.write_text(json.dumps(dict(kind='stream',ok=True,finish_reason='length',server_timings=dict(
        decode_windows=i,draft_n=offers,draft_n_accepted=0,predicted_n=i,decode_window_tokens=i))))
assert a.summarize(*a.load(path), times)['timings_matched']
reject(path,times[::-1])
print('negative fixtures rejected:', negative)
