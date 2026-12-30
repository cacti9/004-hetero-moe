// Full-width fused decode probe. The caller owns device lifetime and firmware.
#include "bh_gsq_device.h"
#include "bh_gsq_quant.h"
#include "quarter.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <vector>

namespace {
constexpr unsigned K=5120, F=2304, NT=6, E=6;
constexpr uint64_t BASE=768ull<<20, LIMIT=2ull<<30;
uint32_t mix(uint32_t x) { x ^= x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; return x^(x>>16); }
float rnd(uint32_t x) { return (float(int(mix(x)&65535)-32768)/32768.0f); }
std::vector<uint8_t> matrix(unsigned rows, unsigned k, unsigned fmt, unsigned seed) {
    std::vector<uint8_t> result; result.reserve(size_t(rows/16)*bh_strip_bytes(fmt,k));
    std::vector<float> w(size_t(16)*k);
    for(unsigned s=0;s<rows/16;++s) {
        for(size_t i=0;i<w.size();++i) w[i]=0.025f*rnd(seed+uint32_t(size_t(s)*w.size()+i));
        auto p=fmt==BH_FMT_BFP4 ? bh_gsq::pack_strip_bfp4(w.data(),k,false) :
               fmt==BH_FMT_IQ3 ? bh_gsq::pack_strip_iq3(w.data(),k,bh_gsq::default_iq3_codebook()) :
               fmt==BH_FMT_TQ1_75 ? bh_gsq::pack_strip_tq1_75(w.data(),k,false) : bh_gsq::pack_strip_bfp2(w.data(),k,false);
        if(p.size()!=bh_strip_bytes(fmt,k)) throw std::runtime_error("unexpected packed strip size");
        result.insert(result.end(),p.begin(),p.end());
    }
    return result;
}
}

// Sparse diagonal projections expose the clamped hidden channels directly.
// Execute only after timing: this overwrites one resident quarter slot.
static void clamp_check(bh_gsq::BlackholeDevice& d, const bh_gsq::ExpertPoolLayout& pool) {
    using namespace bh_gsq;
    constexpr unsigned H=576, T=64;
    const auto fmt=pool.fmt;
    auto diag=[&](unsigned k, const std::vector<float>& values) {
        std::vector<float> w(16*k);
        for(unsigned i=0;i<values.size();++i) w[i*k+i]=values[i];
        return fmt==BH_FMT_BFP4 ? pack_strip_bfp4(w.data(),k,false) : pack_strip_bfp2(w.data(),k,false);
    };
    auto g=diag(K,{-16,16,1,1}), u=diag(K,{1,1,16,-16}), w=diag(H,{1,1,1,1});
    std::vector<uint8_t> gu(2*H/16*g.size()),down(K/16*w.size());
    std::copy(g.begin(),g.end(),gu.begin()); std::copy(u.begin(),u.end(),gu.begin()+gu.size()/2);
    std::copy(w.begin(),w.end(),down.begin()); d.write_expert_slot(pool,0,gu.data(),down.data());
    std::vector<uint16_t> x(T*K,f32_to_bf16(1.f)),out(T*K),ids(T);
    std::vector<float> weights(T,1.f);
    for(unsigned t=0;t<T;t++) ids[t]=t;
    auto check=[&](unsigned n) {
        const float expect[]={-16.f/(1.f+std::exp(16.f)),10.f/(1.f+std::exp(-10.f)),10.f/(1.f+std::exp(-1.f)),-10.f/(1.f+std::exp(-1.f))};
        std::printf("CLAMP T=%u gate_neg=%g gate_pos=%g up_pos=%g up_neg=%g\n",n,bf16_to_f32(out[0]),bf16_to_f32(out[1]),bf16_to_f32(out[2]),bf16_to_f32(out[3]));
        for(unsigned t=0;t<n;t++) for(unsigned j=0;j<4;j++)
            if(!(std::abs(bf16_to_f32(out[t*K+j])/expect[j]-1.f)<0.04f)) throw std::runtime_error("clamp mismatch");
    };
    BhMoeExpertEntry a{}; a.run_dn=1; a.n_tok=1; a.weight[0]=1.f;
    d.exec_moe_layer_bf16(x.data(),1,K,&a,1,out.data(),K,10.f); check(1);
    BhPrefillMoeEntry b{}; b.run_dn=1; b.n_tok=T;
    d.exec_prefill_moe_layer_bf16(256ull<<20,32ull<<20,x.data(),T,K,&b,1,ids.data(),weights.data(),T,out.data(),K,10.f); check(T);
}

void decode(bh_gsq::BlackholeDevice& d, unsigned fmt, bool quarter) {
    using namespace bh_gsq;
    if (d.usable_tiles()!=120) throw std::runtime_error("decode requires exactly 120 registered physical workers; cap device before constructing probe");
    if(fmt!=BH_FMT_BFP4 && fmt!=BH_FMT_BFP2 && fmt!=BH_FMT_IQ3 && fmt!=BH_FMT_TQ1_75) throw std::runtime_error("format");
    static_assert((BH_CHUNK_K/16)*272<=BH_IQ3_UNPACK_BYTES && BH_IQ3_LUT_ADDR+2048<=BH_MOE_CMD_ADDR);
    if(fmt==BH_FMT_IQ3) d.upload_iq3_lut(default_iq3_codebook());
    // 3 GU strips and 3 down strips per worker maximum, including T=6:
    // output 3*6*64=1152 <= 2048; one expert GU=110592 and H=27648 fit wave buffers.
    if (3u*NT*64u>BH_MOE_OUT_LIMIT_BYTES || NT*2u*F*4u>BH_MOE_GU_BYTES || NT*F*2u>BH_MOE_H_BYTES || K*16u>BH_MOE_XPACK_BYTES)
        throw std::runtime_error("decode firmware L1 geometry incompatible");
    auto gu=matrix(2*F,K,fmt,11), dn=matrix(K,F,fmt,0x92163);
    std::vector<uint16_t> x(NT*K);
    for(unsigned t=0;t<NT;++t) for(unsigned k=0;k<K;++k) x[t*K+k]=f32_to_bf16(0.5f*rnd(0x53127u+t*K+k));
    // Exact quantized strip proxy, followed by CPU SwiGLU and BF16 hidden rounding.
    std::vector<float> hidden_fp(NT*2*F);
    for(unsigned s=0;s<2*F/16;++s) for(unsigned t=0;t<NT;++t) {
        float y[16]; matvec_strip_proxy(gu.data()+size_t(s)*bh_strip_bytes(fmt,K),fmt,K,x.data()+t*K,y,nullptr,true);
        std::copy(y,y+16,hidden_fp.begin()+t*2*F+s*16);
    }
    std::vector<uint16_t> h(NT*F);
    for(unsigned t=0;t<NT;++t) for(unsigned j=0;j<F;++j) {
        float g=std::min(hidden_fp[t*2*F+j],10.0f);
        float u=std::clamp(hidden_fp[t*2*F+F+j],-10.0f,10.0f);
        h[t*F+j]=f32_to_bf16((g/(1.0f+std::exp(-g)))*u);
    }
    std::vector<float> ref(NT*K);
    for(unsigned t=0;t<NT;++t) for(unsigned s=0;s<K/16;++s)
        matvec_strip_proxy(dn.data()+s*bh_strip_bytes(fmt,F),fmt,F,h.data()+t*F,ref.data()+t*K+s*16,nullptr,true);
    const unsigned Q=quarter ? 4 : 1;
    auto pool=d.init_expert_pool(0,1,F/Q,K,fmt,BASE,LIMIT);
    if(pool.ksplit_gu!=quarter || pool.max_slots<E*Q || pool.pool_base<BASE || pool.pool_base+uint64_t(E)*Q*pool.slot_stride>LIMIT)
        throw std::runtime_error("decode expert pool incompatible or exceeds channel bounds");
    for(unsigned t=0;t<120;++t) if(pool.gu_tile_strips[t]>3 || pool.dn_tile_strips[t]>3)
        throw std::runtime_error("decode strip distribution incompatible");
    // Shared GU values; rotate down by 37 strips per slot to detect wrong offsets or weights.
    constexpr unsigned shift=37;
    for(unsigned e=0;e<E;++e) {
        if(quarter) p150::write_quarters(d,pool,e,gu,dn);
        else d.write_expert_slot(pool,e,gu.data(),dn.data());
        std::rotate(dn.begin(),dn.begin()+shift*bh_strip_bytes(fmt,F),dn.end());
    }
    std::printf("POOL fmt=%u Q=%u ksplit=%d slot_per_channel=%u slot_total=%llu\n",fmt,Q,int(pool.ksplit_gu),Q*pool.slot_stride,8ull*Q*pool.slot_stride);
    std::vector<uint16_t> out(NT*K);
    for(unsigned tokens : {1u,4u,6u}) for(unsigned experts : {1u,2u,4u,6u}) {
        std::vector<BhMoeExpertEntry> ent(experts*Q);
        for(unsigned e=0;e<experts;++e) for(unsigned q=0;q<Q;++q) {
            auto &a=ent[e*Q+q]; a.run_gu=0; a.run_dn=1; a.dram_delta_gu=a.dram_delta_dn=(e*Q+q)*pool.slot_stride; a.n_tok=tokens;
            for(unsigned t=0;t<tokens;++t) { a.tok_idx[t]=t; a.weight[t]=0.5f+0.125f*e; }
        }
        auto run=[&] { d.exec_moe_layer_bf16(x.data(),tokens,K,ent.data(),experts*Q,out.data(),K,10.0f); };
        run();
        for (unsigned i=0;i<tokens*K;++i) if (!std::isfinite(bf16_to_f32(out[i])))
            throw std::runtime_error("decode validation nonfinite output");
        double err=0, norm=0;
        for(unsigned t=0;t<tokens;++t) for(unsigned j=0;j<K;++j) {
            double actual=bf16_to_f32(out[t*K+j]), expected=0;
            for(unsigned e=0;e<experts;++e) expected+=ref[t*K+(j+e*shift*16)%K]*ent[e*Q].weight[t];
            if(!std::isfinite(actual)) throw std::runtime_error("decode validation nonfinite output");
            err+=(actual-expected)*(actual-expected); norm+=expected*expected;
        }
        double rel=std::sqrt(err/(norm+1e-30));
        if(!std::isfinite(rel) || rel>0.05) { std::fprintf(stderr,"decode validation FAILED fmt=%u T=%u E=%u rel=%g\n",fmt,tokens,experts,rel); throw std::runtime_error("decode proxy mismatch; no timing reported"); }
        for(unsigned i=0;i<5;++i) run();
        std::vector<double> us; us.reserve(100);
        for(unsigned i=0;i<100;++i) { auto a=std::chrono::steady_clock::now(); run(); auto b=std::chrono::steady_clock::now(); us.push_back(std::chrono::duration<double,std::micro>(b-a).count()); }
        std::sort(us.begin(),us.end());
        std::printf("decode fmt=%u T=%u E=%u full_ff=%u proxy_full_rel=%.5g p50_us=%.3f p95_us=%.3f n=100 Q=%u\n",fmt,tokens,experts,F,rel,us[49],us[94],Q);
        if(quarter && tokens==NT && experts==E) {
            // Reuse exactly the same pool for 512 tokens, routed one full expert/token.
            // Repeat each of the six input vectors; compare every output to the CPU proxy.
            constexpr unsigned T=512;
            std::vector<uint16_t> px(T*K),py(T*K),ids;
            std::vector<float> weights;
            for(unsigned t=0;t<T;++t) std::copy_n(x.data()+(t%NT)*K,K,px.data()+t*K);
            std::vector<BhPrefillMoeEntry> pf(E*Q);
            for(unsigned i=0;i<E*Q;++i) {
                auto &a=pf[i]; a.run_gu=0; a.run_dn=1; a.dram_delta_gu=a.dram_delta_dn=i*pool.slot_stride;
                a.pair_offset=ids.size();
                for(unsigned t=0;t<T;t++) if((t/NT)%E==i/Q) { ids.push_back(t); weights.push_back(1.0f); }
                a.n_tok=ids.size()-a.pair_offset;
            }
            d.exec_prefill_moe_layer_bf16(256ull<<20,32ull<<20,px.data(),T,K,pf.data(),pf.size(),ids.data(),weights.data(),ids.size(),py.data(),K,10.0f);
            double pe=0,pn=0;
            for(unsigned t=0;t<T;t++) for(unsigned j=0;j<K;j++) {
                double expected=ref[(t%NT)*K+(j+((t/NT)%E)*shift*16)%K],delta=bf16_to_f32(py[t*K+j])-expected;
                pe+=delta*delta; pn+=expected*expected;
            }
            if(!(pn>0 && pe/pn<0.05*0.05)) throw std::runtime_error("shared-pool prefill mismatch");
            auto saved=out; run();
            if(out!=saved) throw std::runtime_error("decode changed after prefill");
            std::printf("SHARED fmt=%u T=%u rel=%.6g decode_roundtrip=exact\n",fmt,T,std::sqrt(pe/pn));
        }
    }
    if(quarter) clamp_check(d,pool);
}
