// SPDX-License-Identifier: Apache-2.0
#include "nano_validate.h"
#include <cassert>
#include <cstdio>
#include <limits>
using namespace nano_fw;

int main() {
    unsigned used[2][8]{}, first[2]{};
    unsigned idle=0;
    for (unsigned t=0;t<120;++t) {
        for (unsigned w=0;w<2;++w) {
            unsigned c=t%8;
            auto r=bh_nano_run(t,w,c);
            assert(r.dram_coord==c && r.format_flags==(7u|(2u<<8)));
            assert(r.k==(w?4096u:768u) && r.strips==(w?(t<48):2u+(t<16)));
            if (!r.strips) { ++idle; continue; }
            assert(r.output_offset==first[w]);
            assert(r.dram_addr==BH_NANO_BASE+221184u*w+used[w][c]);
            unsigned stride=bh_strip_dram_stride(BH_FMT_BFP4,r.k);
            assert(stride==(w?36864u:6912u));
            assert((r.dram_addr|stride)%64==0);
            used[w][c]+=r.strips*stride;
            first[w]+=r.strips*16;
            assert(uint64_t(r.dram_addr)+r.strips*stride+(BH_NANO_SLOTS-1)*BH_NANO_SLOT_BYTES < BH_DRAM_CHANNEL_BYTES);
            for (unsigned n=1;n<=8;++n) {
                const unsigned padded=(n*r.strips*16+63u)&~63u;
                assert(BH_OUTPUT_ADDR+4*padded<=BH_MOE_TMP8_ADDR);
                assert(h_local+2*padded<=BH_MOE_ACC_ADDR);
                if (!w) {
                    unsigned end=(n-1)*8192u+first[w]*2u;
                    assert(end<=n*8192u && h_stage(0)+end<=h_stage(1) && h_stage(1)+end<=h_local);
                } else assert((n-1)*3072u+first[w]*4u<=n*3072u);
            }
        }
    }
    assert(first[0]==4096 && first[1]==768 && idle==72);
    for (auto &p:used) for (auto bytes:p) assert(bytes==221184u);
    BhMoeExpertEntry e[80]{};
    BhMoeLayerHeader h{8,80,768,768,0,0,0,0};
    auto ok=[&]{return valid(h,e,32+h.num_experts*96);};
    for(unsigned i=0;i<80;++i) {
        e[i].run_dn=1; e[i].n_tok=1; e[i].tok_idx[0]=i%8;
        e[i].dram_delta_gu=e[i].dram_delta_dn=(BH_NANO_SLOTS-i-1)*BH_NANO_SLOT_BYTES;
        e[i].weight[0]=0.25f;
    }
    assert(ok() && !valid(h,e,max_cmd-1));
    e[79].tok_idx[0]=0; assert(!ok()); // eleventh route
    h.num_experts=81; assert(!ok()); h.num_experts=0; assert(!ok());
    h.num_experts=10;
    for (unsigned n=1;n<=8;++n) {
        h.num_tokens=n;
        for (unsigned i=0;i<10;++i) {
            e[i].n_tok=n;
            for (unsigned j=0;j<n;++j) e[i].tok_idx[j]=n-j-1;
        }
        assert(ok());
    }
    h.num_tokens=9; assert(!ok()); h.num_tokens=8;
    e[0].tok_idx[0]=0; assert(!ok()); e[0].tok_idx[0]=8; assert(!ok()); e[0].tok_idx[0]=7;
    e[0].weight[1]=std::numeric_limits<float>::infinity(); assert(!ok()); e[0].weight[1]=-0.5f;
    e[0].dram_delta_dn=0; assert(!ok());
    e[0].dram_delta_gu=0; assert(ok());
    e[0].dram_delta_gu=e[0].dram_delta_dn=64; assert(!ok());
    e[0].dram_delta_gu=e[0].dram_delta_dn=BH_NANO_SLOTS*BH_NANO_SLOT_BYTES; assert(!ok());
    puts("PASS layouts, 120 tiles/72 zero-DN, both stages, T1..8, 1..80 entries, malformed boundaries");
}
