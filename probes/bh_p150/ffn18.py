"""T432 STQ prompt peer overlay for the T392 source tree.

patch(root) changes only root/models/deepseek41/prefill_ffn_stq.cpp.  Apply
on a private tree *after* installing the T392 BH hooks and before compiling.
The caller must arrange the placement/exclusive-home invariants and rebuild
all consumers of the BH headers. No files from the source tree are imported.
"""
from pathlib import Path


def patch(root: Path) -> list[str]:
    rel = Path('models/deepseek41/prefill_ffn_stq.cpp')
    path = Path(root) / rel
    text = path.read_text()
    def replace(old: str, new: str) -> None:
        nonlocal text
        if text.count(old) != 1:
            raise ValueError(f'ffn18: expected exactly one anchor in {rel}: {old!r}')
        text = text.replace(old, new, 1)

    replace('#include "models/deepseek41/prefill_ffn_internal.hpp"\n',
            '#include "models/deepseek41/prefill_ffn_internal.hpp"\n'
            '#include "bh_peer.hpp"\n#include "merge_check.hpp"\n')
    replace('''        const auto src = tier_->locate(tl, e);
        if (src.dev || src.pinned || src.peer) continue;
        if (reads.size() % batch''', '''        const auto src = tier_->locate(tl, e);
        // Exclusive BH homes have no local source in supported prompt chunks.
        // Long chunks must retain their local backing and ordinary read-ahead.
        if (auto* bh = tier_->bh_peer(); bh && bh->exclusive() && bh->owns(il, e) && rows <= 2048) {
            if (src.dev || src.pinned || src.peer) { err = "duplicate hot home"; return false; }
            continue;
        }
        if (src.dev || src.pinned || src.peer) continue;
        if (reads.size() % batch''')
    replace('''    struct ActiveExp {
''', '''    // STQ peer reduction uses the same map sentinel as BH. Keep the
    // devices separate, including above the cutoff where BH takes no rows.
    if (tier_ && tier_->bh_peer() && sp) {
        err = "deepseek41: BH and STQ peer sharing cannot coexist";
        return false;
    }
    // route_bh consumes complete expert buckets and writes -1 for each
    // remotely computed pair, before either local or STQ peer planning.
    const float* bh_acc = nullptr;
    if (!route_bh(il, T, x, w, out, st, by, map_h, bh_acc, err)) return false;
    struct ActiveExp {
''')
    replace('''    weighted_sum_tokens(rows_, map_, w, T, K, n, out, st, peer_acc_dev);
    return true;
''', '''    // BH and the STQ share cannot both supply an accumulator. route_bh
    // rejects the latter configuration for supported BH chunks.
    if (bh_acc && peer_acc_dev) { err = "deepseek41: conflicting peer accumulators"; return false; }
    weighted_sum_tokens(rows_, map_, w, T, K, n, out, st, bh_acc ? bh_acc : peer_acc_dev);
    if (bhcheck::enabled() && tier_ && tier_->bh_peer() && (il == 0 || il == 19 || il == 20 || il == 39) &&
        !bhcheck::verify(il, T, tier_->bh_peer(), h_ids_, w, nullptr, nullptr,
                         bh_reference_.empty() ? nullptr : bh_reference_.data(), nullptr, map_h, rows_, out, st, err)) return false;
    return true;
''')
    path.write_text(text)
    return [rel.as_posix()]
