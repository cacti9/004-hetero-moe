// Included once within namespace basalt::core, in expert_tier_ram.cpp.
// Checked diagnostic only. The stock planner still reserves the full uniform amount.
bool ExpertTier::lab302_begin(uint64_t estimate, std::string& err) {
    const char* mode = std::getenv("LAB302_CAPS");
    if (!mode) return true;
    auto fail = [&](const char* s){ err = std::string("LAB302 rejected: ") + s; return false; };
    using namespace ista_variable_caps;
    Caps selected{222,222,222,222,222,222,203,216,207,190,194,177,212,222,180,222,153,208,191,222,
                  172,205,198,222,174,153,183,219,156,217,214,205,222,222,211,211,208,222,222,222};
    if (std::string(mode)=="uniform") selected.fill(204);
    else if (std::string(mode)!="variable") return fail("mode");
    if (lab302_ || n_layers_!=40 || n_expert_!=384 || s_.layers.size()!=40 || s_.top_k!=6 ||
        s_.n_embd!=5120 || s_.n_ff!=2304 || s_.resident_budget!=(57ULL<<30) || s_.expert_cache!=2280 ||
        !s_.diag_tier_frozen || s_.diag_tier_ram>=0 || s_.diag_tier_vram>=0 || s_.route_tail_skip ||
        split_stage() || split_.on() || lead_on_ || s_.shared_pool || !peers_.empty() || homes_.peer ||
        s_.gpus.cards.size()!=1 || direct_vram_ssd_ || ram_places_ || any_per_expert() || !base_cap_.empty() ||
        homes_.main!=33 || per_layer_!=33 || homes_.ram!=204 || homes_.file!=147 || exact_per_layer_!=57 ||
        rank_.size()!=15360 || res_.size()!=15360 || owner_.size()!=1320 || base_lo_.size()!=41 ||
        !file_.data() || !file_.size() || !s_.range.size() || s_.range.offset>file_.size() ||
        s_.range.size()>file_.size()-s_.range.offset) return fail("geometry");
    Sizes sizes{};
    uint64_t rankhash=14695981039346656037ULL;
    for(int l=0;l<40;++l){
        sizes[l]=s_.layers[l].blob_bytes;
        if (sizes[l]!=pinned_blob_bytes[l] || base_lo_[l]!=33*l || base_n(l)!=33) return fail("layer");
        bool seen[384]={};
        for(int r=0;r<384;++r){
            int e=ranked(l,r);
            if(e<0 || e>=384 || seen[e] || res_[384*l+e]!=-1) return fail("rank");
            seen[e]=true;
            rankhash=(rankhash^uint64_t(e))*1099511628211ULL;
            const auto off=blob_off_at(l,e);
            if(blob_bytes_at(l,e)!=sizes[l] || off<s_.range.offset || off-s_.range.offset>s_.range.size() ||
               sizes[l]>s_.range.size()-(off-s_.range.offset)) return fail("file");
        }
    }
    if(rankhash!=0xd3855c578685ce23ULL) return fail("rank digest");
    try {
        Plan plan(sizes,homes_.main,homes_.ram,homes_.peer,selected);
        if(estimate!=plan.baseline().raw || plan.total().padded!=61350084608ULL ||
           plan.total().raw!=(selected[0]==204?61326028800ULL:61319854080ULL)) return fail("budget");
        std::copy(selected.begin(),selected.end(),lab302_cap_);
    } catch(const std::exception&) { return fail("plan"); }
    lab302_=true;
    return true;
}

// Nonrecoverable invariant violations never continue with an invalid pointer or schedule.
void ExpertTier::lab302_require(bool pass, int site) const {
    if(!pass){std::fprintf(stderr,"LAB302 stop site=%d\n",site); std::_Exit(114);}
}
void ExpertTier::lab302_slot(int l, int slot) const {
    lab302_require(l>=0 && l<40 && slot>=0 && slot<lab302_cap_[l] && spare_[l]==lab302_cap_[l] &&
                   ram_[l] && ram_[l]==ram_allocations_[l].data() &&
                   (slot+1)*s_.layers[l].blob_bytes<=ram_allocations_[l].bytes(),1);
}
// No GPU promotion, lending, reseeding or spare encounters allowed. RAM may evict copy sources.
bool ExpertTier::lab302_map(int l, bool attached, bool initial) const {
    if (l<0 || l>=40 || spare_[l]!=lab302_cap_[l] || ram_compact_[l] ||
        (attached && (ext_per_layer_!=24 || owner_.size()!=2280))) return false;
    bool used[222]={};
    int count=0;
    for(int r=0;r<384;++r){
        const int e=ranked(l,r), i=l*384+e;
        const int gpu=r<33 ? l*33+r : (attached && r<57 ? 1320+l*24+r-33 : -1);
        if(res_[i]!=gpu || (gpu>=0 && owner_[gpu]!=e)) return false;
        const int slot=ram_idx_[i];
        if(slot<-1 || slot>=lab302_cap_[l] || (r<33 && slot>=0)) return false;
        if(initial && (slot>=0)!=(r>=33 && r<33+lab302_cap_[l])) return false;
        if(slot>=0){if(used[slot]) return false; used[slot]=true; ++count;}
    }
    if(initial){
        int next=0;
        for(int e=0;e<384;++e){int s=ram_idx_[l*384+e]; if(s>=0 && s!=next++) return false;}
    }
    return count==lab302_cap_[l];
}
bool ExpertTier::lab302_ready(std::string& err){
    if(!lab302_) return true;
    if(lab302_attached_ || !reads_.is_open() || ram_pins_.size()!=40 || ram_bytes()!=(lab302_cap_[0]==204?61326028800ULL:61319854080ULL)){
        err="LAB302 reader or size"; return false;
    }
    for(int l=0;l<40;++l){
        auto& a=ram_allocations_[l]; auto& p=ram_pins_[l];
        if(!lab302_map(l,true,true) || p.registered_bytes<a.bytes() || p.registered_bytes>a.capacity() ||
           p.allocation_backed!=a.allocation_pinned()){err="LAB302 seed/pin";return false;}
        std::fprintf(stderr,"LAB302 layer=%d primary=33 copy=24 ram=%d spare=%d file=%d raw=%llu capacity=%llu registered=%llu vmm=%d\n",
                     l,lab302_cap_[l],spare_[l],351-lab302_cap_[l],(unsigned long long)a.bytes(),
                     (unsigned long long)a.capacity(),(unsigned long long)p.registered_bytes,int(p.allocation_backed));
    }
    lab302_attached_=true;
    return true;
}
