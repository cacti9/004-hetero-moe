"""Extract only the pinned CPU planning statements. Run from repo root."""
import hashlib
from pathlib import Path

src = Path('.scratch/T003/basalt')
out = Path('.scratch/T135')
out.mkdir(exist_ok=True)


def copy(name, sha):
    data = (src / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError('not T003 b9761d8: ' + name)
    path = out / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data)
    lines = data.decode().splitlines(keepends=True)
    return lambda a, b: ''.join(lines[a-1:b])


copy('include/basalt/core/tier_policy.hpp', '9e4aa107c160537c1e74f78f998c39d91a77377c64a2b43a53f7e505a41fff8c')
ram = copy('src/core/expert_tier_ram.cpp', '14f644ef45fbb50208103921e84b5a4291c29f4794983ee2e65b9e014d441c2b')
load = copy('src/core/ram_load.cpp', '41e150aff84e9ecc9e742b2d3e08633b98ba2c7c9add37e106e9433cd3f0c85f')
lookup = copy('src/core/expert_tier_lookup.cpp', '7c3de7a5aa17f0b9588312d06b49826801292d507a3a3d966d029dc62ed0334b')
tier = copy('src/core/expert_tier.cpp', 'f5f63621323148d5c6d684a0daadc3288da758b87b08fee201a73f8750038a7c')
(out / 'helpers.inc').write_text(load(312, 315) + tier(968, 973))
# Remove peer setup/placement, variable base slots, discovery and pinning. Keep
# the real calls into allocate and plan.add. Large layouts only reach metadata.
stock = ''.join([
    ram(54,54), ram(57,60), ram(65,66), ram(98,98), ram(100,101),
    '        int n_main = 0;\n', ram(104,104), ram(128,135), ram(154,159),
    '                case core::policy::Place::Peer: return false;\n',
    ram(173,181), ram(183,209), ram(212,221),
    '    padded_total = ram_total;\n    const bool huge = false, all_devices = false;\n'
    '    const std::vector<int>* scope = nullptr;\n', ram(231,240),
    '    if (metadata_only) return true;\n', ram(243,244), ram(250,251),
    ram(262,279), ram(284,290), lookup(234,242)])
(out / 'stock.inc').write_text(stock)
# Negative control: filter TT from the sinks, leave allocation uniform.
filtered = stock.replace('::load_ram(', '::load_filtered(').split('uint64_t ExpertTier::ram_bytes')[0]
anchor = '            const int e = ranked(l, r);'
assert filtered.count(anchor) == 1
(out / 'filtered.inc').write_text(filtered.replace(anchor, anchor + '\n            if (caps.tt(l, r)) continue;'))
