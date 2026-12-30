"""Produce a CPU-only planner slice plus the T135 allocation controls."""
from hashlib import sha256
from pathlib import Path

old = Path('probes/ista_caps')
out = Path('.scratch/T141')
out.mkdir(exist_ok=True)
# Reuse the original file hashes and exact slice boundaries; redirect the
# extractor's output before running it. No dependency on T135 scratch state.
extract = (old / 'extract.py').read_text()
assert extract.count('.scratch/T135') == 1
exec(compile(extract.replace('.scratch/T135', '.scratch/T141'), 'T135.extract', 'exec'), {})

layout = Path('.scratch/T049/experts.layout').read_bytes()
assert sha256(layout).hexdigest() == '3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b'
(out / 'layout.txt').write_bytes(layout)
header = Path('.scratch/T003/basalt/include/basalt/core/ram_load.hpp').read_bytes()
assert sha256(header).hexdigest() == '8d1866838938b9dd1c82f9068a802a9a59f1d93695c837802b22a91f45991f8d'


def slices(text, *ranges):
    lines = text.splitlines(keepends=True)
    return ''.join(''.join(lines[a-1:b]) for a,b in ranges)


(out / 'policy.inc').write_text(slices(header.decode(), (103,119), (133,140), (162,227), (238,241)))
cpp = (out / 'src/core/expert_tier.cpp').read_text()
# Preserve the exact ordinary-v5 branches. Host inputs are injected by the
# harness. No host queries, direct staging, peer or unified memory branches.
(out / 'planner.inc').write_text(slices(cpp,
    (102,113), (142,142), (253,253), (302,337), (346,360),
    (369,382), (430,431), (433,433), (440,443)))
(out / 'charge.inc').write_text(slices(cpp, (444,449)))
(out / 'deduct.inc').write_text(slices(cpp, (673,679)))
fixture = (old / 'native.cpp').read_text().split('constexpr uint64_t blob =')[0]
assert '#include "capped.inc"' in fixture
(out / 'allocator.inc').write_text(fixture + '} // namespace basalt::core\n')
