// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "bh_gsq_device.h"
#include "bh_gsq_quant.h"
#include <algorithm>
#include <stdexcept>
#include <vector>

namespace p150 {
// Input is the full [G;U] and D in bh-gsq strip order. Quartering at
// multiples of 16 preserves the quantized values; D needs new chunk headers.
inline void write_quarters(bh_gsq::BlackholeDevice& dev, const bh_gsq::ExpertPoolLayout& pool,
                           uint32_t slot, const std::vector<uint8_t>& gu, const std::vector<uint8_t>& dn) {
    constexpr unsigned H=576, F=4*H, K=5120;
    const size_t block=H/16*bh_strip_bytes(pool.fmt,K);
    const size_t s0=bh_strip_bytes(pool.fmt,F), s1=bh_strip_bytes(pool.fmt,H);
    if(!pool.ksplit_gu || pool.n_ff!=H || pool.n_embd!=K || slot>=pool.max_slots/4 ||
       gu.size()!=8*block || dn.size()!=K/16*s0 || (pool.fmt!=BH_FMT_BFP4 && pool.fmt!=BH_FMT_BFP2))
        throw std::runtime_error("bad quarter pool/shape");
    std::vector<uint8_t> g(2*block),d(K/16*s1);
    for(unsigned q=0;q<4;q++) {
        for(unsigned m=0;m<2;m++) std::copy_n(gu.data()+(4*m+q)*block,block,g.data()+m*block);
        for(unsigned s=0;s<K/16;s++) bh_gsq::slice_strip_k_range(dn.data()+s*s0,pool.fmt,F,q*H/16,H/16,d.data()+s*s1);
        dev.write_expert_slot(pool,slot*4+q,g.data(),d.data());
    }
}
}
