"""Private T392 lookup/direct transformations for the exclusive STQ tier.

Run on the caller's private src/src after tier18.patch. tier18 checks the
profile against bh_->owns and supplies max-width RAM places (not compact).
Prefill >2048 uses locate + file staging, NOT lookup: don't hide unexpected
residents from its duplicate check, or suppress transient reads there.
"""
from hashlib import sha256
from pathlib import Path


_LOOKUP = 'core/expert_tier_lookup.cpp'
_DIRECT = 'core/expert_tier_direct.cpp'
_T392 = {
    _LOOKUP: 'fe27d6f8f65bfea7e74f5fb32dfa63da7f19ad60b17e5a93953f2ea6ccea94ff',
    _DIRECT: '87ae15bd01f2a9097caddcf8b485fd568b1ea2272b5ff627d777b1c72e64e1a2',
}


def _replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f'tier18_lookup: expected a unique match for {old!r}')
    return text.replace(old, new, 1)


def patch(root: Path) -> list[str]:
    root = Path(root)
    files = {}
    for name, expected in _T392.items():
        raw = (root / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f'tier18_lookup: expected T392 {name}')
        files[name] = raw.decode()

    # T392 checked ownership AFTER read_misses had already evicted RAM,
    # installed the new mapping and started I/O. Validate the entire batch
    # before it can mutate anything. -1 is a masked row, not an expert.
    t = _replace(files[_LOOKUP],
        '        if(bh_ && bh_->exclusive() && bh_->owns(layer,e)) {err="hot ID leaked into lookup"; return false;}\n', '')
    t = _replace(t, '    const uint64_t now = ++tick_;', '''    if (bh_ && bh_->exclusive()) {
        if (k < 0 || k > kMaxK) { err = "P150 bad lookup width"; return false; }
        const uint64_t stride = s_.layers[(size_t) layer].blob_bytes;
        for (int i = 0; i < k; ++i) {
            const int e = ids[i];
            if (e == -1) continue;
            if (e < 0 || e >= n_expert_) { err = "P150 bad expert id"; return false; }
            if (bh_->owns(layer, e)) { err = "hot ID leaked into lookup"; return false; }
            const uint64_t bytes = blob_bytes_at(layer, e);
            if (!bytes || bytes > stride) { err = "P150 invalid STQ blob width"; return false; }
        }
    }
    const uint64_t now = ++tick_;''')
    # Keep duplicate-first's live-copy/busy/request checks. RAM placement is
    # by slot, but read length and file offset are the *incoming* expert's.
    t = _replace(t, '    const ExpertTierSpec::Layer& el = s_.layers[(size_t) layer];\n', '')
    t = _replace(t, 'ram_[(size_t) layer] + (size_t) slot * el.blob_bytes, &read_states_[read]',
                 'ram_ptr(layer, e), &read_states_[read]')
    # claim() serves both immediate fetch and deferred promotion. A home swap
    # must have a real outgoing owner: using the max stride as the outgoing
    # length on an empty v8 slot can over-read it and lose the swap spare.
    t = _replace(t, '    if (claims_ >= claim_cap_ || free_events_.empty()) {', '''    const bool exclusive = bh_ && bh_->exclusive();
    if (exclusive && (e < 0 || e >= n_expert_ || bh_->owns(layer, e) || !pinned(layer, e) ||
                      src != ram_ptr(layer, e))) return -1;
    if (claims_ >= claim_cap_ || free_events_.empty()) {''')
    t = _replace(t, '    if (o >= 0) res_[(size_t) layer * n_expert_ + o] = -1;', '''    if (exclusive) {
        const uint64_t stride = s_.layers[(size_t) layer].blob_bytes;
        if (!bytes || bytes > stride || (home && o < 0)) return -1;
        if (o >= 0 && (o >= n_expert_ || bh_->owns(layer, o) ||
                       res_[(size_t) layer * n_expert_ + o] != slot ||
                       blob_bytes_at(layer, o) > std::min(stride, slot_cap(layer, slot)))) return -1;
    }
    if (o >= 0) res_[(size_t) layer * n_expert_ + o] = -1;''')
    # Repeated IDs share one read and must not claim two slots during a
    # single deferred promotion pass (res_ isn't updated until land()).
    t = _replace(t, '    if (s_.diag_tier_frozen) return;\n    for (int i = 0; i < lk.k; ++i) {', '''    if (s_.diag_tier_frozen) return;
    const bool exclusive = bh_ && bh_->exclusive();
    bool claimed[384] = {};   // exclusive P150 geometry checked at open
    for (int i = 0; i < lk.k; ++i) {
        if (exclusive && (lk.dropped[i] || lk.experts[i] < 0 || lk.experts[i] >= 384 ||
                          bh_->owns(layer, lk.experts[i]) || claimed[lk.experts[i]])) continue;''')
    t = _replace(t, '        claim(layer, lk.experts[i], lk.host[i], copy_stream_, /*homes_too=*/true, /*whole=*/false, /*later=*/true);',
                 '''        const int32_t slot = claim(layer, lk.experts[i], lk.host[i], copy_stream_, /*homes_too=*/true, /*whole=*/false, /*later=*/true);
        if (exclusive && slot >= 0) claimed[lk.experts[i]] = true;''')
    files[_LOOKUP] = t

    # Direct SSD bypasses claim() and read_misses(). Cover demand and both
    # ranked/recall seeding (including retained physical slot reuse).
    t = _replace(files[_DIRECT], '''            if (bh_ && bh_->exclusive() && bh_->owns(l,e)) return;
            if (free_slots <= 0) return;
            if (e < 0 || e >= n_expert_ || res_[base + (size_t) e] >= 0) return;''', '''            if (free_slots <= 0) return;
            if (e < 0 || e >= n_expert_ || res_[base + (size_t) e] >= 0) return;
            if (bh_ && bh_->exclusive() && bh_->owns(l, e)) return;''')
    files[_DIRECT] = _replace(t, '        order[n_ord++] = i;', '''        const int e = lk.experts[i];
        if (e < 0 || e >= n_expert_ || (bh_ && bh_->exclusive() && bh_->owns(layer, e))) continue;
        order[n_ord++] = i;''')
    for name, text in files.items():
        (root / name).write_text(text)
    return list(files)
