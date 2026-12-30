// In bh_gsq, beside the legacy slot writer. Keep 5T3S reconstruction and the
// down projection's 16-column chunk headers; place directly in eight stripes.
thread_local uint8_t* sink10=nullptr;
void fill10(const ExpertPoolLayout& pool,const uint8_t* src,uint8_t* image,size_t channel) {
    constexpr uint32_t fmt=BH_FMT_BFP4;
    constexpr size_t k=5120,h=576,f=4*h,block=h/16*bh_strip_bytes(fmt,k),dn=bh_strip_bytes(fmt,h);
    constexpr size_t gsz=bh_strip_dram_stride(fmt,3072);
    static_assert(15*gsz+40*dn==622080 && dn==bh_strip_dram_stride(fmt,h));
    if(pool.fmt!=fmt || pool.n_embd!=k || pool.n_ff!=h || !pool.ksplit_gu || pool.slot_stride!=622080 ||
       pool.gu_tile_off.size()!=120 || pool.dn_tile_off.size()!=120) throw std::runtime_error("unexpected pool");
    for(size_t q=0;q<4;q++) {
        auto* out=image+q*pool.slot_stride;
        size_t used[8]{};
        for(size_t t=0;t<120;t++) {
            auto c=t%8;
            if(pool.gu_tile_off[t]!=used[c]) throw std::runtime_error("GU layout");
            // Each projection has 36 strips = 12 groups of 5 tiles, no group crosses G/U.
            build_ksplit_5t3s_tile(t%60,fmt,src+(4*(t/60)+q)*block,out+c*channel+used[c]);
            used[c]+=gsz;
        }
        for(size_t t=0;t<120;t++) {
            auto c=t%8;
            if(pool.dn_tile_off[t]!=used[c] || used[c]+pool.dn_tile_strips[t]*dn>pool.slot_stride ||
               pool.dn_tile_strip0[t]+pool.dn_tile_strips[t]>320) throw std::runtime_error("D layout");
            for(size_t s=0;s<pool.dn_tile_strips[t];s++) {
                auto* in=src+8*block+(pool.dn_tile_strip0[t]+s)*bh_strip_bytes(fmt,f);
                slice_strip_k_range(in,fmt,f,q*h/16,h/16,out+c*channel+used[c]); used[c]+=dn;
            }
        }
        for(auto v:used) if(v!=pool.slot_stride) throw std::runtime_error("channel coverage");
    }
}
