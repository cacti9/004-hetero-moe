#!/usr/bin/env python3
"""Generate the private T322 sparse overlay from the exact T313 receipt."""
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
source = ROOT / '.scratch/T313'
target = ROOT / '.scratch/T322'
pin = 'e1891389d81d1e1034ed62cef68c7527b1ca326defa680d8df90c1b8d2d57de2'
sha = lambda b: hashlib.sha256(b).hexdigest()
manifest = (source / 'manifest').read_bytes()
if sha(manifest) != pin:
    raise SystemExit('T313 manifest hash mismatch')
entries = []
for line in manifest.decode('ascii').splitlines():
    digest, name = line.split(' ', 1)
    p = Path(name)
    if p.is_absolute() or '..' in p.parts or not p.parts or any((source / 'overlay' / Path(*p.parts[:i])).is_symlink() for i in range(1, len(p.parts)+1)):
        raise SystemExit('unsafe input path')
    data = (source / 'overlay' / p).read_bytes()
    if sha(data) != digest or any(n == name for n, _ in entries):
        raise SystemExit('T313 overlay mismatch')
    entries.append((name, data))
if len(entries) != 7 or {str(p.relative_to(source / 'overlay')) for p in (source / 'overlay').rglob('*') if p.is_file()} != {n for n, _ in entries}:
    raise SystemExit('T313 sparse tree mismatch')

def replace(text, old, new):
    if text.count(old) != 1:
        raise SystemExit('unexpected T313 hook')
    return text.replace(old, new)

out = []
for name, data in entries:
    t = data.decode('utf-8')
    if name.endswith('lab302_caps.hpp'):
        t = replace(t, '    for (std::size_t l=0; l<layers; ++l) {\n      if (caps[l] < 150', '    if (caps[0] != 204 && caps[0] != 198 && caps[0] != 189)\n      throw std::invalid_argument("unsupported cap");\n    for (std::size_t l=0; l<layers; ++l) {\n      if (caps[l] != caps[0]) throw std::invalid_argument("nonuniform cap");\n      if (caps[l] < 150')
        t = replace(t, '    check_budget(total_, baseline_);', '    check_budget(total_, baseline_, caps[0] == 204 ? 16*mib :\n                 caps[0] == 198 ? 1799356416ULL : 4487270400ULL);')
    elif name.endswith('expert_tier_ram.cpp'):
        t = replace(t, '    Caps selected{222,222,222,222,222,222,203,216,207,190,194,177,212,222,180,222,153,208,191,222,\n                  172,205,198,222,174,153,183,219,156,217,214,205,222,222,211,211,208,222,222,222};\n    if (std::string(mode)=="uniform") selected.fill(204);\n    else if (std::string(mode)!="variable") return fail("mode");', '    Caps selected{};\n    if (std::string(mode)=="uniform") selected.fill(204);\n    else if (std::string(mode)=="low198") selected.fill(198);\n    else if (std::string(mode)=="low189") selected.fill(189);\n    else return fail("mode");')
        t = replace(t, 'plan.total().padded!=61350084608ULL ||\n           plan.total().raw!=(selected[0]==204?61326028800ULL:61319854080ULL)', 'plan.total().padded!=(selected[0]==204?61350084608ULL:selected[0]==198?59550728192ULL:56904122368ULL) ||\n           plan.total().raw!=(selected[0]==204?61326028800ULL:selected[0]==198?59531120640ULL:56838758400ULL)')
        t = replace(t, 'lab302_cap_[0]==204?61326028800ULL:61319854080ULL', 'lab302_cap_[0]==204?61326028800ULL:lab302_cap_[0]==198?59531120640ULL:56838758400ULL')
        t = replace(t, 'ram_total!=61350084608ULL', 'ram_total!=(lab302_cap_[0]==204?61350084608ULL:lab302_cap_[0]==198?59550728192ULL:56904122368ULL)')
    elif name.endswith('expert_tier.cpp'):
        t = replace(t, 'lab302_cap_[0]==204?"uniform":"variable"', 'lab302_cap_[0]==204?"uniform":lab302_cap_[0]==198?"low198":"low189"')
    out.append((name, t.encode('utf-8')))

os.umask(0o077)
target.mkdir(exist_ok=False)
for name, data in out:
    p = target / 'overlay' / name
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('xb') as f:
        f.write(data)
with (target / 'manifest').open('xb') as f:
    f.write(''.join(f'{sha(data)} {name}\n' for name, data in out).encode('ascii'))
print(sha((target / 'manifest').read_bytes()))
