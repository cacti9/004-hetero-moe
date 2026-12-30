#pragma once
// Independent scalar FP32 model of the compact stage path. This models the
// mathematical activation, not SFPU approximations or Tensix accumulation.
namespace expert {
inline uint16_t round_bf16(float x) {
    auto u=std::bit_cast<uint32_t>(x);
    return uint16_t((u+0x7fff+((u>>16)&1))>>16);
}
inline Words project_cpu(const Words& a,const Words& b,unsigned kt,unsigned nt) {
    need(a.size()==kt*128 && b.size()==kt*nt*(bfp_page/4),"bad CPU projection extent");
    Words out(nt*128);
    for(unsigned n=0;n<nt;++n) {
        float sums[8][32]{};
        for(unsigned base=0;base<kt;base+=8) for(unsigned k=base;k<base+8;++k) {
            const auto* page=&b.at((k*nt+n)*(bfp_page/4));
            for(unsigned j=0;j<32;++j) {
                float weights[32];
                for(unsigned c=0;c<32;++c) {
                    const unsigned p=face_index(j,c);
                    auto exponent=(page[p/64]>>(8*(p/16%4)))&255u;
                    unsigned code=(page[16+p*bits/32]>>(p*bits%32))&(2*sign_bit-1);
                    int mag=int(code&(sign_bit-1));
                    weights[c]=std::ldexp(float((code&sign_bit)?-mag:mag),int(exponent)-127-(int(bits)-2));
                }
                for(unsigned r=0;r<8;++r) {
                    auto word=a[k*128+(j/16)*64+r*8+(j%16)/2];
                    float x=fp32(uint16_t(word>>(16*(j%2))));
                    for(unsigned c=0;c<32;++c) sums[r][c]+=x*weights[c];
                }
            }
        }
        for(unsigned r=0;r<8;++r) for(unsigned c=0;c<32;++c)
            out[n*128+(c/16)*64+r*8+(c%16)/2] |= uint32_t(round_bf16(sums[r][c]))<<(16*(c%2));
    }
    return out;
}
inline void cpu_chain(const Words& x,const Fixture& f,unsigned rows) {
    Readback raw;
    raw[0]=convert(project_cpu(x,f.gate,160,72),true);
    raw[1]=convert(project_cpu(x,f.up,160,72),true);
    raw[2].resize(raw[0].size());
    for(size_t i=0;i<raw[0].size();++i) for(unsigned shift:{0,16}) {
        float g=std::min(fp32(uint16_t(raw[0][i]>>shift)),10.f);
        float u=std::clamp(fp32(uint16_t(raw[1][i]>>shift)),-10.f,10.f);
        raw[2][i]|=uint32_t(round_bf16(g/(1.f+std::exp(-std::max(g,-80.f)))*u))<<shift;
    }
    raw[3]=convert(project_cpu(convert(raw[2],false),f.down,72,160),true);
    std::cout<<"compact scalar CPU vs pinned packed oracle\n";
    need(compare(raw,f,rows),"compact scalar reference mismatch");
}
}
