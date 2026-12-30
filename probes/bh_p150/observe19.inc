    // Called in the worker only after the original synchronous dispatch returns.
    // Never change input, firmware, outputs, or the caller's strict rejection.
    void observe19(uint32_t seq) noexcept {
        try {
            const auto a=diag19::inspect(*this);
            const bool bad=a.bad || a.inactive;
            if(!bad && (pf || counts[layer%2][0].calls>1)) return;
            diag19::Capture cap;
            const bool singleton=!pf && T==1;
            diag19::describe(*this,seq,a,stderr,singleton?&cap:nullptr);
            if(!bad || !singleton) return;
            std::fprintf(stderr,"BH19 capture=%d entries=%zu\n",int(diag19::save(cap)),dec.size());
            // At T=1 gather is 10 KiB, below distributed H and its prepack region.
            auto& card=*cards[layer%2];auto& d=card.d;
            std::vector<uint16_t> check(K);
            d.read_tile_l1(0,BH_GATHER_ADDR,check.data(),2*K);
            const int same_y=(check==y);
            d.read_tile_l1(0,BH_INPUT_ADDR,check.data(),2*K);
            const int same_x=(check==x);
            const size_t hidden=dec.size()*576;
            std::vector<uint16_t> h(hidden), packed(hidden);
            d.read_tile_l1(0,BH_MOE_H_ADDR,h.data(),2*hidden);
            d.read_tile_l1(0,0x0ec000u,packed.data(),2*hidden);
            int stale=0;
            for(size_t e=0;e<dec.size();++e) for(int j=0;j<576;++j)
                stale+=packed[e*576+j]!=h[((j/16)*dec.size()+e)*16+j%16];
            std::fprintf(stderr,"BH19 input_eq=%d gather_eq=%d H_bad=%zu pack_bad=%zu H_pack_diff=%d\n",same_x,same_y,
                size_t(std::count_if(h.begin(),h.end(),diag19::nonfinite)),size_t(std::count_if(packed.begin(),packed.end(),diag19::nonfinite)),stale);
            // Only sample tiles owning the first eight failures; no command or GO writes.
            for(int k=0;k<std::min(8,a.bad);++k) {
                const unsigned j=a.first[k];
                const unsigned tile=j<3840?j/48:80+(j-3840)/32;
                const unsigned offset=j-card.pool.dn_tile_strip0[tile]*16;
                require(tile<120 && offset<card.pool.dn_tile_strips[tile]*16,"owner");
                std::array<uint32_t,48> acc{};
                d.read_tile_l1(tile,BH_MOE_ACC_ADDR,acc.data(),64*card.pool.dn_tile_strips[tile]);
                std::fprintf(stderr,"BH19 i=%u tile=%u lane=%u acc=0x%08x\n",j,tile,offset,acc[offset]);
            }
        } catch(...) {std::fprintf(stderr,"BH19 observer error\n");}
    }
