// SPDX-License-Identifier: Apache-2.0
// Caller must have loaded compatible volatile firmware and reserved these DRAM ranges.
#include "bh_gsq_device.h"
#include "bh_gsq_quant.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <stdexcept>
#include <vector>

namespace {
constexpr uint32_t K=5120, H=576, E=6, Q=4;
constexpr uint64_t MiB=1024ull*1024, SCR=256*MiB, SCR_N=32*MiB, POOL=320*MiB, END=512*MiB;
std::vector<uint8_t> pack(const std::vector<float>& w, uint32_t rows, uint32_t k, unsigned fmt) {
    const auto stride=bh_strip_bytes(fmt,k);
    std::vector<uint8_t> out(size_t(rows/16)*stride);
    for (uint32_t s=0;s<rows/16;++s) {
        const float *p=w.data()+size_t(s)*16*k;
        std::vector<uint8_t> v;
        if(fmt==BH_FMT_BFP4) v=bh_gsq::pack_strip_bfp4(p,k,false);
        else if(fmt==BH_FMT_BFP2) v=bh_gsq::pack_strip_bfp2(p,k,false);
        else if(fmt==BH_FMT_IQ3) v=bh_gsq::pack_strip_iq3(p,k,bh_gsq::default_iq3_codebook());
        else v=bh_gsq::pack_strip_tq1_75(p,k,false);
        if(v.size()!=stride) throw std::runtime_error("unexpected packed strip size");
        std::memcpy(out.data()+size_t(s)*stride,v.data(),stride);
    }
    return out;
}
}

// fmt is a BH_FMT_* value.  Six independent full experts each consist of
// four 576-wide independently generated quarters; each token routes to one
// full expert. Four entries contribute to the same Y inside one PF command.
void prefill(bh_gsq::BlackholeDevice& d, unsigned fmt) {
    if (d.usable_tiles()!=120) throw std::runtime_error("prefill requires exactly 120 tiles");
    if(fmt!=BH_FMT_BFP4 && fmt!=BH_FMT_BFP2 && fmt!=BH_FMT_TQ1_75 && fmt!=BH_FMT_IQ3) throw std::runtime_error("format");
    if(fmt==BH_FMT_IQ3) d.upload_iq3_lut(bh_gsq::default_iq3_codebook());
    static_assert(SCR>=256*MiB && SCR+SCR_N<=POOL && END<=BH_DRAM_CHANNEL_BYTES);
    // Geometry bound before init_expert_pool writes run tables: each of 15
    // tiles/channel holds <= one GU strip (IQ3 unsplit) and <= three DN strips.
    const uint64_t per_slot=(15ull*(bh_strip_dram_stride(fmt,K)+3ull*bh_strip_dram_stride(fmt,H))+4095)&~4095ull;
    if(per_slot*E*Q>END-POOL) throw std::runtime_error("pool bound exceeded");
    auto pool=d.init_expert_pool(0,1,H,K,fmt,POOL,END);
    if(pool.ksplit_gu!=(fmt!=BH_FMT_IQ3) || pool.pool_base!=POOL || pool.max_slots<E*Q ||
       uint64_t(pool.slot_stride)*E*Q>END-POOL)
        throw std::runtime_error("unexpected expert pool geometry");
    std::mt19937 rng(1542); std::normal_distribution<float> wd(0.f,0.015f);
    std::vector<float> gu(size_t(2*H)*K), dn(size_t(K)*H);
    for(uint32_t s=0;s<E*Q;++s) {
        for(float& v:gu) v=wd(rng);
        for(float& v:dn) v=wd(rng);
        auto pg=pack(gu,2*H,K,fmt), pd=pack(dn,K,H,fmt);
        d.write_expert_slot(pool,s,pg.data(),pd.data());
    }
    std::normal_distribution<float> xd(0.f,0.2f);
    for(uint32_t T: {512u,2048u}) {
        std::vector<uint16_t> x(size_t(T)*K), y(size_t(T)*K);
        for(auto& v:x) v=bh_gsq::f32_to_bf16(xd(rng));
        std::vector<BhPrefillMoeEntry> ent;
        std::vector<uint16_t> tok; std::vector<float> wt;
        for(uint32_t e=0;e<E;++e) for(uint32_t q=0;q<Q;++q) {
            BhPrefillMoeEntry a{}; a.run_gu=0; a.run_dn=1;
            a.dram_delta_gu=a.dram_delta_dn=(e*Q+q)*pool.slot_stride;
            a.pair_offset=uint32_t(tok.size());
            for(uint32_t t=e;t<T;t+=E) { tok.push_back(uint16_t(t)); wt.push_back(1.f); }
            a.n_tok=uint32_t(tok.size())-a.pair_offset; ent.push_back(a);
        }
        auto run=[&]{ d.exec_prefill_moe_layer_bf16(SCR,SCR_N,x.data(),T,K,ent.data(),uint32_t(ent.size()),tok.data(),wt.data(),uint32_t(tok.size()),y.data(),K,10.f); };
        run();
        // Compare one token of each expert with four independent fused decodes.
        double dot=0, aa=0, bb=0, err=0;
        for(uint32_t e=0;e<E;++e) {
            std::vector<float> ref(K,0.f), part(K);
            for(uint32_t q=0;q<Q;++q) {
                auto delta=(e*Q+q)*pool.slot_stride;
                d.exec_expert_batch(0,1,x.data()+size_t(e)*K,K,part.data(),K,1,delta,delta,10.f);
                for(uint32_t j=0;j<K;++j) ref[j]+=part[j];
            }
            for(uint32_t j=0;j<K;++j) {
                float a=ref[j], b=bh_gsq::bf16_to_f32(y[size_t(e)*K+j]);
                if(!std::isfinite(a)||!std::isfinite(b)) throw std::runtime_error("non-finite output");
                dot+=double(a)*b; aa+=double(a)*a; bb+=double(b)*b; err+=double(a-b)*(a-b);
            }
        }
        double cos=dot/(std::sqrt(aa*bb)+1e-30), rel=std::sqrt(err/(aa+1e-30));
        std::printf("prefill T=%u fmt=%u 6 full experts 4 quarters: cosine=%.8f relL2=%.6g\n",T,fmt,cos,rel);
        if(!(cos>0.999 && rel<0.05)) throw std::runtime_error("prefill decode parity failed");
        std::vector<double> times;
        for(int i=0;i<5;i++) {
            const auto t0=std::chrono::steady_clock::now(); run();
            times.push_back(std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t0).count());
            for(auto v:y) if(!std::isfinite(bh_gsq::bf16_to_f32(v))) throw std::runtime_error("nonfinite");
        }
        std::sort(times.begin(),times.end());
        std::printf("prefill T=%u fmt=%u median_ms=%.3f tokens/s=%.2f n=5 min_ms=%.3f max_ms=%.3f\n",T,fmt,times[2],T*1000./times[2],times.front(),times.back());
    }
}
