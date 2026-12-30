// CPU-only T100. Use the same header-only row packers selected by Metalium's
// FP32 16-column B-format path; no TT runtime, executor, or device linkage.
#include "bfp_simd.hpp"
#include <bit>
#include <cmath>
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"

namespace {
using namespace tt::tt_metal::bfp_simd;

// Input IQ1_S N x K; local scratch is one 16N x 256K stripe transposed.
void stripe(const uint8_t* w, int row_size, float x[256][16]) {
    for (int n=0;n<16;n++,w+=row_size) {
        _Float16 d;
        std::memcpy(&d,w,2);
        for (int g=0;g<8;g++) {
            uint16_t h;
            std::memcpy(&h,w+34+2*g,2);
            float s=float(d)*(1+2*((h>>12)&7));
            float delta=(h&32768) ? -.125f : .125f;
            for (int p=0;p<4;p++) {
                unsigned i=w[2+4*g+p] | (((h>>(3*p))&7)<<8);
                auto gr=reinterpret_cast<const int8_t*>(&iq1s_grid[i]);
                for (int j=0;j<8;j++) x[g*32+p*8+j][n]=s*(gr[j]+delta);
            }
        }
    }
}

template<int W>
void convert(RowPacker<W-1,float> fn, const float* x, int tile, int face_row,
             uint8_t* pages, float* y) {
    auto* start=pages+tile*(64+128*W);
    auto* exp=start+face_row;
    auto* data=start+64+face_row*2*W;
    fn(x,exp,data);
    // Nonzero IQ inputs are normal, far from FP32 underflow even after scaling.
    float step=*exp ? std::bit_cast<float>(uint32_t(*exp-(W-2))<<23) : 0;
    for (int j=0;j<16;j++) {
        unsigned q=W==4 ? (data[j/2]>>(4*(j%2)))&15 : data[j];
        constexpr int sign=1<<(W-1);
        y[j]=((q&sign)? -int(q&(sign-1)) : int(q))*step;
    }
}
} // namespace

extern "C" void expand(const uint8_t* iq, int N, int K, float* matrices, uint8_t* pg4, uint8_t* pg8) {
    auto p4=select_row_packer<3,float>();
    auto p8=select_row_packer<7,float>();
    alignas(64) float x[256][16], dst[3][16][256];
    for (int n=0;n<N;n+=16) for (int k=0;k<K;k+=256) {
        stripe(iq+(n*(K/256)+k/256)*50, K/256*50, x);
        for (int t=0;t<256;t++) {
            int tile=((k+t)/32)*(N/32)+n/32;
            int row=32*((t/16)%2)+16*((n/16)%2)+t%16;
            float r4[16],r8[16];
            convert<4>(p4,x[t],tile,row,pg4,r4);
            convert<8>(p8,x[t],tile,row,pg8,r8);
            for (int j=0;j<16;j++) {
                dst[0][j][t]=r4[j];
                dst[1][j][t]=r8[j];
                auto u=std::bit_cast<uint32_t>(x[t][j]);
                dst[2][j][t]=std::bit_cast<float>((u+32767u+((u>>16)&1u))&0xffff0000u);
            }
        }
        for (int fmt=0;fmt<3;fmt++) for (int j=0;j<16;j++)
            std::memcpy(matrices+((fmt*N+n+j)*K+k),dst[fmt][j],256*sizeof(float));
    }
}
