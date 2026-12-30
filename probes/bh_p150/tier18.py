"""Private STQ v8 exclusive-bank tier patch for the T392 + T401/T407 tree.

The caller supplies the src/src root with the two overrides already installed.
This patch deliberately fails closed on unexpected source or unsupported geometry.
"""
from pathlib import Path


def _replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"tier18: expected one source match, got {text.count(old)}: {old[:100]!r}")
    return text.replace(old, new, 1)


def patch(root: Path) -> list[str]:
    root = Path(root)
    files = {name: (root / name).read_text() for name in (
        'core/expert_tier.cpp', 'core/expert_tier_ram.cpp', 'core/expert_tier_plan.cpp')}
    t = files['core/expert_tier.cpp']
    t = _replace(t,
        's_.route_tail_skip || s_.route_prior || s_.gpus.cards.size() != 1 || any_per_expert ||\n            !s_.path.ends_with("DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt")',
        's_.route_tail_skip || s_.route_prior || s_.gpus.cards.size() != 1 || !any_per_expert ||\n            !s_.path.ends_with("/DeepSeek-V4.1-Flash-1214-STQ-2.250bpw.basalt")')
    t = _replace(t,
        '        for (const auto& el : s_.layers) if (el.clamp != 10.f)',
        '''        uint64_t packed = 0;
        for (int l = 0; l < n_layers_; ++l) {
            if (!has_per_expert(l)) { err = "P150 requires v8 per-expert geometry on every layer"; return false; }
            uint64_t largest = 0;
            for (int e = 0; e < n_expert_; ++e) {
                const uint64_t size = blob_bytes_at(l,e);
                if (!size || size > 11288064ull) { err = "P150 v8 expert size"; return false; }
                largest = std::max(largest,size);
                packed += size;
            }
            if (largest != s_.layers[(size_t) l].blob_bytes) { err = "P150 v8 slot stride"; return false; }
        }
        if (packed != 153566576640ull || s_.expert_profile.empty()) { err = "expected STQ 2.250 and explicit rank profile"; return false; }
        for (const auto& el : s_.layers) if (el.clamp != 10.f)''')
    t = _replace(t, 'const int start=bh_->exclusive()?55:245;',
                 'if (!bh_->exclusive()) { err="P150 requires an exclusive T400 bank"; return false; }\n            constexpr int start=55;')
    t = _replace(t, '    const bool unified = core::current_device_unified_memory();',
                 '    if (!bh_) { err="STQ dual bank required"; return false; }\n    const bool unified = core::current_device_unified_memory();')
    t = _replace(t,
        '    if (cap_per_layer_ >= 0) {\n        copies = (int) std::min<int64_t>(copies, cap_per_layer_);',
        '    if (bh_ && bh_->exclusive()) cap_per_layer_ = cap_per_layer_ >= 0 ? std::min<int64_t>(cap_per_layer_, 54) : 54;\n    if (cap_per_layer_ >= 0) {\n        copies = (int) std::min<int64_t>(copies, cap_per_layer_);')
    t = _replace(t,
        '        if (s_.diag_tier_ram >= 0) slots = std::min(s_.diag_tier_ram, n_expert_);\n        return slots;',
        '''        if (s_.diag_tier_ram >= 0) {
            if (bh_ && bh_->exclusive()) slots = std::min(slots, std::min(s_.diag_tier_ram, n_expert_));
            else slots = std::min(s_.diag_tier_ram, n_expert_);
        }
        if (bh_ && bh_->exclusive()) {
            // Native spilling v8 charges homes to the resident budget; swap
            // spare and padding are separate, as in the stock physical guard.
            slots = std::min(slots, (int)(63887638528ull / one_each_ram));
        }
        return slots;''')
    # The direct-file bypass and unified carve recalculate homes after ram_in;
    # demand a conventional RAM cache in this private exclusive deployment.
    t = _replace(t,
        '    const bool use_compact_est = any_per_expert && homes_.ram > 0 && homes_.file == 0;',
        '''    if (bh_ && bh_->exclusive() &&
        (homes_.main <= 0 || homes_.main > 54 || homes_.peer != 0 || homes_.ram <= 0 ||
         homes_.file < 75 || homes_.main + homes_.ram + homes_.file != n_expert_ || direct_vram_ssd_)) {
        err = "P150 exclusive tier requires primary 1..54 and a nonempty RAM tier with 75 card homes";
        return false;
    }
    const bool use_compact_est = any_per_expert && homes_.ram > 0 && homes_.file == 0;''')
    files['core/expert_tier.cpp'] = t
    t = files['core/expert_tier_ram.cpp']
    t = _replace(t,
        'if(hot && (homes_.main<=0 || homes_.main>55 || homes_.ram+homes_.main<=55 || homes_.file<75 || homes_.main+homes_.ram+homes_.file!=384 || !peers_.empty()))',
        'if(hot && (homes_.main<=0 || homes_.main>54 || homes_.ram<=0 || homes_.file<75 || homes_.main+homes_.ram+homes_.file!=384 || !peers_.empty()))')
    t = _replace(t,
        '''            const int count=75, first=homes_.main, end=first+homes_.ram+count;
            if (n_main!=first || int(held.size())!=homes_.ram) {err="hot home totals"; return false;}
            for(int r=0;r<384;r++) {
                const size_t j=(size_t)l*384+ranked(l,r);
                const bool ram=(r>=first && r<55) || (r>=55+count && r<end);
                if((ram_idx_[j]>=0)!=ram || (res_[j]>=0)!=(r<first)) {err="bad exclusive home";return false;}
            }
            std::fprintf(stderr,"BH homes L=%d primary=%d ram=%zu file=%d card=%d RAM_ranks=%d:54,%d:%d\\n",l,n_main,held.size(),homes_.file-count,count,first,55+count,end-1);''',
        '''            const int count=75, first=homes_.main;
            if (n_main!=first || int(held.size())!=homes_.ram) {err="hot home totals"; return false;}
            int noncard = 0;
            for(int r=0;r<384;r++) {
                const size_t j=(size_t)l*384+ranked(l,r);
                const bool card = r>=55 && r<130;
                const int pos = card ? -1 : noncard++;
                const bool ram = pos>=first && pos<first+homes_.ram;
                if((ram_idx_[j]>=0)!=ram || (res_[j]>=0)!=(pos>=0 && pos<first) || bh_->owns(l,ranked(l,r))!=card) {err="bad exclusive home";return false;}
            }
            if (first+homes_.ram > 55)
                std::fprintf(stderr,"BH homes L=%d primary=%d ram=%zu file=%d card=%d RAM_ranks=%d:54,130:%d\\n",l,n_main,held.size(),homes_.file-count,count,first,first+homes_.ram+count-1);
            else
                std::fprintf(stderr,"BH homes L=%d primary=%d ram=%zu file=%d card=%d RAM_ranks=%d:%d\\n",l,n_main,held.size(),homes_.file-count,count,first,first+homes_.ram-1);''')
    t = _replace(t, '    const bool huge = !core::pin_reaches_cma(ram_total);',
                 '''    if (bh_) std::fprintf(stderr,"BH STQ v8 RAM allocated=%llu homes=%d spare=1 per layer\\n",(unsigned long long)ram_total,cover_);
    const bool huge = !core::pin_reaches_cma(ram_total);''')
    t = _replace(t, '    open_fetch_scratch();\n    return true;', r'''    if (bh_) for (int l=0; l<n_layers_; ++l) {
        const int primary = (int)live_n(l), copies = (int)ext_per_layer_;
        const size_t base = (size_t)l*n_expert_;
        if (primary != homes_.main || primary != base_n(l) || copies < 0 ||
            primary+copies > 54 || primary+copies > cap_per_layer_) {
            err="P150 post-seed geometry"; return false;
        }
        bool seen[384] = {};
        uint64_t used = 0, capacity = 0;
        int filled = 0;
        for (int i=0; i<primary+copies; ++i) {
            const int32_t slot = (int32_t)(i < primary ? base_lo_[(size_t)l]+i
                : base_slots()+(int64_t)l*copies+i-primary);
            const uint64_t cap = slot_cap(l,slot);
            capacity += cap;
            const int e = owner_[(size_t)slot];
            if (e == -1 && i >= primary) continue;
            if (e < 0 || e >= 384 || seen[e] || bh_->owns(l,e) || busy_[(size_t)slot] ||
                res_[base+e] != slot || blob_bytes_at(l,e) > cap ||
                (ram_idx_[base+e] >= 0) != (i >= primary)) {
                err="P150 post-seed slot conflict"; return false;
            }
            used += blob_bytes_at(l,e);
            seen[e] = true;
            ++filled;
        }
        for (int e=0; e<384; ++e) if ((res_[base+e]>=0) != seen[e] ||
                (bh_->owns(l,e) && ram_idx_[base+e]>=0)) {
            err="P150 post-seed reverse conflict"; return false;
        }
        std::fprintf(stderr,"BH seed L=%d primary=%d copies=%d filled=%d slots=%d bytes=%llu capacity=%llu conflicts=0\n",
            l,primary,copies,filled,primary+copies,(unsigned long long)used,(unsigned long long)capacity);
    }
    open_fetch_scratch();
    return true;''')
    files['core/expert_tier_ram.cpp'] = t
    t = files['core/expert_tier_plan.cpp']
    for fn in ('bulk_place(int layer, int e, uint64_t stamp)',
               'place_with_reloc(int layer, int e, bool allow_base, uint64_t stamp)'):
        sig = 'bool ExpertTier::' + fn + ' {'
        t = _replace(t, sig, sig + '\n    if (bh_ && bh_->owns(layer,e)) return false;')
    t = _replace(t, '    const int64_t n = ext_n_;', '''    if (bh_ && (per_layer_ + ext_n_ > 54 || per_layer_ + ext_n_ > cap_per_layer_)) {
        tier_failed_ = true;
        return;
    }
    const int64_t n = ext_n_;''')
    t = _replace(t, '    if (!core::policy::holds_exact(exact_per_layer_, per_layer_, ext_n_)) {',
                 '''    if (bh_) std::fprintf(stderr,"BH STQ v8 primary=%lld copy_plan=%lld cap=%lld\\n",
        (long long)per_layer_,(long long)ext_n_,(long long)cap_per_layer_);
    if (!core::policy::holds_exact(exact_per_layer_, per_layer_, ext_n_)) {''')
    # Verify both directions after every completed GPU copy refill, not just startup.
    # Variable capacity classes can leave extension slots empty; primary homes must exist.
    t = _replace(t, 'bool ExpertTier::grow_finish() { return finish_bulk(); }', r'''bool ExpertTier::grow_finish() {
    if (!finish_bulk()) return false;
    if (!bh_ || !std::getenv("BH_VERIFY") || ext_per_layer_ == 0) return true;
    int gpu=0, hot=0, conflicts=0, mapped=0;
    if (owner_.size()!=slot_total() || owner_.size()>54*40) return false;
    for(int l=0;l<n_layers_;++l) {
        const int64_t lo=base_lo_[l], ext=base_slots()+l*ext_per_layer_;
        for(int e=0;e<n_expert_;++e) {
            const int j=l*n_expert_+e, slot=res_[j];
            if (bh_->owns(l,e)) { ++hot; if(slot>=0 || ram_idx_[j]>=0) ++conflicts; }
            if(slot<0) continue;
            ++mapped;
            if(!((slot>=lo && slot<lo+base_n(l)) || (slot>=ext && slot<ext+ext_per_layer_)) ||
               owner_[slot]!=e || blob_bytes_at(l,e)>slot_cap(l,slot)) ++conflicts;
        }
        for(int i=0;i<base_n(l)+ext_per_layer_;++i) {
            const int64_t slot=i<base_n(l)?lo+i:ext+i-base_n(l);
            const int e=owner_[slot];
            if(e==-1 && i>=base_n(l)) continue;
            if(e<0 || e>=n_expert_ || res_[l*n_expert_+e]!=slot || bh_->owns(l,e)) ++conflicts;
            ++gpu;
        }
    }
    if (mapped!=gpu) ++conflicts;
    std::fprintf(stderr,"BH occupancy step=%lld gpu=%d slots=%zu hot=%d conflicts=%d\n",(long long)token_,gpu,owner_.size(),hot,conflicts);
    return hot==3000 && !conflicts;
}''')
    files['core/expert_tier_plan.cpp'] = '#include <cstdio>\n#include <cstdlib>\n' + t
    # Validate every replacement before touching the caller's tree.
    for name, text in files.items():
        (root / name).write_text(text)
    return list(files)
