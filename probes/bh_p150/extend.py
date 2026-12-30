"""After overlay.py, before link.sh: split long prefill with optional live numerical audit."""
from pathlib import Path
import shutil
here=Path(__file__).resolve().parent
src=here.parents[1]/'.scratch/T376/src/src/models/deepseek41'
shutil.copyfile(here/'merge_check.hpp',src/'merge_check.hpp')
def patch(name,*edits):
    f=src/name; s=f.read_text()
    for old,new in edits:
        assert s.count(old)==1,old
        s=s.replace(old,new)
    f.write_text(s)
header=('#include "models/deepseek41/prefill_ffn_internal.hpp"','#include "models/deepseek41/prefill_ffn_internal.hpp"\n#include "merge_check.hpp"')
patch('prefill_ffn_internal.hpp',('    bool route_bh(', '    std::vector<float> bh_reference_;\n    bool route_bh('))
def check(extra):
    call=f'    weighted_sum_tokens(rows_, map_, w, T, K, g_.n_embd, out, st, {extra});'
    return (call,call+'''
    if (bhcheck::enabled() && tier_ && tier_->bh_peer() && (il == 0 || il == 19 || il == 20) &&
        !bhcheck::verify(il, T, tier_->bh_peer(), h_ids_, w, nullptr, nullptr,
                         bh_reference_.empty() ? nullptr : bh_reference_.data(), nullptr, map_h, rows_, out, st, err)) return false;''')
patch('prefill_ffn.cpp',header,('    auto* bh = tier_ ?', '    bh_reference_.clear();\n    auto* bh = tier_ ?'),('T > 2048 || g_.n_used','T > 8192 || g_.n_used'),
      ('''        const int accepted = bh->start(il, T, xy.data(), selected.data(), weights.data(), true);
        if (accepted > 0) bh->finish(xy.data());''','''        int accepted = 0;
        for (int first = 0; first < T; first += 2048) {
            const int span = std::min(2048, T - first);
            float* part = xy.data() + (size_t) first * g_.n_embd;
            const int n = bh->start(il, span, part, selected.data() + first * 6, weights.data() + first * 6, true);
            if (n > 0) bh->finish(part);
            else std::fill_n(part, (size_t) span * g_.n_embd, 0.f);
            accepted += n;
        }
        if (bhcheck::enabled() && (il == 0 || il == 19)) bh_reference_ = xy;'''),check('share.peer_acc'))
patch('prefill_ffn_ahead.cpp',header,check('peer_acc'))
checks=[]
for T,mark in [('T','    tier_->mark_gap(st);   //'),('1','    tier_->mark_gap(st);\n')]:
    before=f'    if (!bh.begin(tier_->bh_peer(), il, {T}, K,'
    checks.extend([(before,f'''    int32_t audit_ids[36] = {{}};
    if (bhcheck::enabled() && tier_->bh_peer() && {T} <= 6) std::copy_n(h_ids_, {T} * K, audit_ids);
'''+before),(mark,f'''    if (bhcheck::enabled() && tier_->bh_peer() && bhcheck::sample({T}, il, rp.bh != nullptr)) {{
        if (!bhcheck::verify(il, {T}, tier_->bh_peer(), audit_ids, w, rp.p, tier_->zero_row(),
                             rp.bh ? sc_->bh_y : nullptr, shared_out, nullptr, nullptr, out, st, err)) return false;
        float audit_w[36];
        if (!bhcheck::copy(audit_w, w, {T} * K * 4) || std::memcmp(audit_w, sc_->bh_w, {T} * K * 4)) {{
            err = "BH weight staging"; return false;
        }}
    }}
'''+mark)])
patch('ops_kernels_routed.cpp',('#include "models/deepseek41/ops_kernels_internal.hpp"','#include "models/deepseek41/ops_kernels_internal.hpp"\n#include "merge_check.hpp"'),*checks)
