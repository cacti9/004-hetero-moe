// CPU-only bridge for bank.py. No device, runtime, or engine linkage.
#include "basalt/core/expert_cache.hpp"
#include "basalt/ggml/ggml.h"
#include "bh_gsq_quant.h"
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>

static_assert(std::endian::native == std::endian::little);
constexpr int K=5120, F=2304;
constexpr size_t GU=2*F/16*bh_strip_bytes(BH_FMT_BFP4,K);
constexpr size_t D=K/16*bh_strip_bytes(BH_FMT_BFP4,F);
static_assert(GU==2*D && GU+D==19906560);

extern "C" int bank_rank(const uint16_t* pairs, int32_t* result) try {
    std::vector<std::pair<int32_t,int32_t>> p;
    for(int i=0;i<40*384;++i) p.emplace_back(pairs[2*i],pairs[2*i+1]);
    std::vector<int32_t> rank;
    std::string err;
    if(!basalt::core::build_expert_rank(p,40,0,40,384,rank,err)) return -1;
    std::copy(rank.begin(),rank.end(),result);
    return 0;
} catch(...) { return -1; }

// Dequantize directly into thread-local 16-row strips. The v5 source and
// quarter.hpp input have identical matrix order; no quartering or padding here.
static bool matrix(const uint8_t* src, uint8_t* dst, ggml_type type, int n, int k) {
    const auto decode=ggml_get_type_traits(type)->to_float;
    const size_t in=16*ggml_row_size(type,k), out=bh_strip_bytes(BH_FMT_BFP4,k);
    int bad=0;
    #pragma omp parallel for schedule(dynamic) reduction(|:bad)
    for(int i=0;i<n/16;++i) {
        try {
            thread_local float strip[16*K];
            decode(src+i*in,strip,16*k);
            if(!std::all_of(strip,strip+16*k,[](float x){ return std::isfinite(x); })) {
                bad=1;
                continue;
            }
            auto packed=bh_gsq::pack_strip_bfp4(strip,k,true);
            if(packed.size()!=out) bad=1;
            else std::memcpy(dst+i*out,packed.data(),out);
        } catch(...) { bad=1; }
    }
    return !bad;
}

extern "C" int bank_convert(const uint8_t* src, size_t bytes, int gu, int dn,
                            uint8_t* dst, size_t capacity) {
    auto iq=[](int t){ return t==16 || t==17 || t==19 || t==22 || t==29; };
    if(!iq(gu) || !iq(dn) || capacity!=GU+D) return -1;
    const auto g=ggml_type(gu), d=ggml_type(dn);
    const size_t split=2*F*ggml_row_size(g,K);
    if(split+K*ggml_row_size(d,F)!=bytes) return -1;
    return matrix(src,dst,g,2*F,K) && matrix(src+split,dst+GU,d,K,F) ? 0 : -1;
}
