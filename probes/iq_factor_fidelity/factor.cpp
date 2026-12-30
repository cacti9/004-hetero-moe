// Standalone IQ1_S k32 projection; no runtime or accelerator linkage.
#include <bit>
#include <cstdint>
#include <cstring>
#include <immintrin.h>
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"

namespace {
// Must match VAR in screen_factor.py. Fixed is the immediate path on the
// *decoded-reference* hidden input, to isolate down summation differences.
enum Mode { Immediate, Deferred, ScaleB, ScaleH, DotB, BothB, GroupB, Combined, Omit, Fixed, Count };
inline float bf(float x) {
    auto u=std::bit_cast<uint32_t>(x);
    return std::bit_cast<float>((u+32767u+((u>>16)&1u))&0xffff0000u);
}
inline float sum32(const float* x) {
    return _mm512_reduce_add_ps(_mm512_add_ps(_mm512_loadu_ps(x),_mm512_loadu_ps(x+16)));
}
struct Ternary {
    __m512 lo,hi;
    float dot(const float* x) const {
        auto a=_mm512_mul_ps(lo,_mm512_loadu_ps(x));
        auto b=_mm512_mul_ps(hi,_mm512_loadu_ps(x+16));
        return _mm512_reduce_add_ps(_mm512_add_ps(a,b));
    }
};
inline __m512 pair_grid(uint64_t a, uint64_t b) {
    return _mm512_cvtepi32_ps(_mm512_cvtepi8_epi32(_mm_set_epi64x(b,a)));
}
}

// x: [batch,1,K] for gate/up; [batch,Count,K] for down.
// out: [batch,Count,parts,N]. Partition by 576, not by IQ block, on down.
extern "C" void project(const uint8_t* iq,int N,int K,int batch,int parts,
                        const float* x,float* out,float* decoded) {
    const int groups=K/32, per=groups/parts, nx=parts==1 ? 1 : Count;
    for (int t=0;t<batch;t++,x+=nx*K,out+=Count*parts*N) {
        float base[Count][160];
        for (int m=0;m<nx;m++) for (int g=0;g<groups;g++)
            base[m][g]=sum32(x+m*K+32*g)*.125f;
        for (int n=0;n<N;n++) for (int p=0;p<parts;p++) {
            float acc[Count]={},bias=0;
            for (int g=p*per;g<(p+1)*per;g++) {
                auto b=iq+50*((n*groups+g)/8);
                _Float16 d; uint16_t h;
                std::memcpy(&d,b,2);
                std::memcpy(&h,b+34+2*(g%8),2);
                float s=float(d)*(2*((h>>12)&7)+1), sign=h&32768 ? -1.f : 1.f;
                uint64_t grid[4];
                for (int j=0;j<4;j++) grid[j]=iq1s_grid[b[2+4*(g%8)+j] | (((h>>(3*j))&7)<<8)];
                Ternary v{pair_grid(grid[0],grid[1]),pair_grid(grid[2],grid[3])};
                if (!t) {
                    auto offset=_mm512_set1_ps(.125f*sign), scale=_mm512_set1_ps(s);
                    float* w=decoded+n*K+32*g;
                    _mm512_storeu_ps(w,_mm512_mul_ps(scale,_mm512_add_ps(v.lo,offset)));
                    _mm512_storeu_ps(w+16,_mm512_mul_ps(scale,_mm512_add_ps(v.hi,offset)));
                }
                float z=v.dot(x+32*g),c=base[0][g]*sign;
                acc[Immediate]+=s*(z+c);
                for (int m=1;m<Count;m++) {
                    if (nx>1) {
                        z=v.dot(x+m*K+32*g);
                        c=base[m][g]*sign;
                    }
                    switch (m) {
                        case Deferred: acc[m]+=s*z; bias+=s*c; break;
                        case ScaleB: acc[m]+=bf(s)*(z+c); break;
                        case ScaleH: acc[m]+=float(_Float16(s))*(z+c); break;
                        case DotB: acc[m]+=s*(bf(z)+c); break;
                        case BothB: acc[m]+=s*(bf(z)+bf(c)); break;
                        case GroupB: acc[m]+=bf(s*(z+c)); break;
                        case Combined: acc[m]+=bf(bf(s)*(bf(z)+bf(c))); break;
                        case Omit: acc[m]+=s*z; break;
                        case Fixed: acc[m]+=s*(z+c); break;
                    }
                }
            }
            acc[Deferred]+=bias;
            for (int m=0;m<Count;m++) out[(m*parts+p)*N+n]=acc[m];
        }
    }
}
