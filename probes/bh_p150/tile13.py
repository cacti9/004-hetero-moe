"""Generate T414 private sources; no file writes, builds or device access on import.

Apply both patch() and patch_aux() before rebuilding the three merge_check TUs
and the dual peer. Use up to eight 2048-token tiles for kMaxChunk (16384),
retaining the original file fallback beyond the native planner's maximum.
"""


def _replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f'tile13: expected {count} occurrence(s) of {old!r}')
    return text.replace(old, new)


_TILES = r'''        int accepted = 0, calls = 0;
        // Only the peer sees tile-local tokens. Keep one logical map, row order,
        // and output buffer for the final weighted_sum_tokens and BH EXACT.
        for (int first = 0; first < T; first += 2048) {
            const int span = std::min(2048, T - first);
            const int32_t* ids = selected.data() + first * 6;
            float* part = xy.data() + (size_t) first * g_.n_embd;
            const int expected = std::count_if(ids, ids + span * 6, [](int32_t e){ return e >= 0; });
            if (!expected) {
                // No worker job: replace the activation, not just the route mask.
                std::fill_n(part, (size_t) span * g_.n_embd, 0.f);
                continue;
            }
            const int n = bh->start(il, span, part, ids, weights.data() + first * 6, true);
            // Join *before* checking counts or reusing any worker storage.
            if (n > 0) bh->finish(part);
            if (n != expected) {
                err = "deepseek41: BH prefill tile count mismatch";
                return false;
            }
            accepted += n;
            ++calls;
        }
        log_tiles(calls, accepted);'''

_LOG = r'''        bh->account(true,T,hits);
        auto log_tiles = [&](int calls, int accepted) {
            if (T > 2048 && bhcheck::enabled())
                std::fprintf(stderr,"BH TILED L=%d T=%d tiles=%d calls=%d hits=%d quarters=%d\n",
                             il, T, (T+2047)/2048, calls, accepted, 4*accepted);
        };
        if (!hits) { log_tiles(0, 0); return true; }'''

_GEOMETRY = '''// 120 workers over 8 channels: each channel has 20 input chunks
// and 40 FP32 output strips per token. Entry and pair arrays are aligned
// at these maxima (the device rounds each array up to a 64-byte boundary).
static_assert(K==5120 && BH_DRAM_CHANNELS==8 && sizeof(BhPrefillMoeEntry)==32);
constexpr size_t max_entries13=75*Q, max_pairs13=2048*R*Q;
static_assert(max_entries13<=BH_PF_MOE_MAX_EXPERTS && max_pairs13==49152);
static_assert(2048*(20+40)*64 + max_entries13*32 + max_pairs13*6 <= scratch_bytes);
static_assert(scratch+scratch_bytes<=base);'''


def patch(prefill_text: str, peer_text: str) -> tuple[str, str]:
    """T394 prefill_ffn.cpp, T407 dual/global_peer.cpp -> private replacements."""
    p = _replace(prefill_text, '    if (T>2048) { bh->account(true,T,0); return true; }',
                 '    if (T>16384) { bh->account(true,T,0); return true; }')
    # At T=16384 a logical result is 320 MiB. In audit mode, retain the
    # assembled buffer itself until verify instead of allocating a second copy.
    p = _replace(p, '        std::vector<float> xy((size_t) T * g_.n_embd), weights(selected.size());',
                 '''        std::vector<float> temporary, weights(selected.size());
        auto& xy = bhcheck::enabled() ? bh_reference_ : temporary;
        xy.resize((size_t) T * g_.n_embd);''')
    p = _replace(p, '        if (accepted > 0 && bhcheck::enabled()) bh_reference_ = xy;\n', '')
    p = _replace(p, '''        bh->account(true,T,hits);
        if (!hits) return true;''', _LOG)
    p = _replace(p, '''        const int accepted = bh->start(il, T, xy.data(), selected.data(), weights.data(), true);
        if (accepted > 0) bh->finish(xy.data());''', _TILES)
    # Each nonempty tile calls the existing start/finish exactly once, so its
    # per-card logical and physical pair counters already sum to full hits.
    s = _replace(peer_text, '    if(pf && t>2048) s->bypass+=6LL*t;',
                 '    if(pf && t>16384) s->bypass+=6LL*t;')
    s = _replace(s, 'void require(bool ok,', _GEOMETRY + '\nvoid require(bool ok,')
    s = _replace(s, 'pre.size()<=BH_PF_MOE_MAX_EXPERTS && token.size()==Q*pairs',
                 '''pre.size()<=max_entries13 && pairs<=size_t(T)*R && token.size()==Q*pairs &&
                    token.size()<=max_pairs13 && token.size()==weight.size()''')
    return p, s


def patch_aux(merge_text: str, ahead_text: str) -> tuple[str, str]:
    """T394 merge_check.hpp, prefill_ffn_ahead.cpp -> private replacements."""
    m = _replace(merge_text, '(!pf || t<=2048) && peer->owns(', '(!pf || t<=16384) && peer->owns(', 2)
    a = _replace(ahead_text, 'if(layer_tokens_.at(l)<=2048) continue;', 'if(layer_tokens_.at(l)<=16384) continue;')
    # start_ahead leaves pf_idx=-1 for exclusive experts. Never form a ring
    # address from it, even for an expert with zero rows between local experts.
    a = _replace(a, '        if (on_peer_[(size_t) l][(size_t) e]) {', '''        auto* bh = tier_->bh_peer();
        if (on_peer_[(size_t) l][(size_t) e] ||
            (bh && bh->exclusive() && layer_tokens_.at(l)<=16384 && bh->owns(l,e))) {''')
    a = _replace(a, '            const int64_t seq = pf_base_[(size_t) l] + pf_idx_[(size_t) l][(size_t) e];',
                 '''            const int32_t piece = pf_idx_[(size_t) l][(size_t) e];
            if (!pf_on_ || !ring_ || ring_pieces_ <= 0 || piece < 0 ||
                (size_t) piece >= pf_list_[l].size() || pf_list_[l][piece] != e) {
                err = "deepseek41: invalid read-ahead ring piece";
                return false;
            }
            const int64_t seq = pf_base_[(size_t) l] + piece;''')
    # Routing must see the same length and global layer used to omit hot weights
    # from the ring. A compressor cut can shorten the later layers of a chunk.
    a = _replace(a, '    const float* peer_acc = nullptr;', '''    if (tier_->bh_peer() && (tier_lo_ != 0 || (size_t) il >= layer_tokens_.size() || layer_tokens_[il] != T)) {
        err = "deepseek41: BH read-ahead plan mismatch";
        return false;
    }
    const float* peer_acc = nullptr;''')
    return m, a
