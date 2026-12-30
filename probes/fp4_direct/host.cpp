// Actual pinned Metalium host row encoder. No TT runtime. Standard B tiles only.
#include "bfp_simd.hpp"
#include <cmath>

namespace {
template<int W>
void convert(const float* a, int k, int n, uint8_t* data, float* decoded) {
    auto row=tt::tt_metal::bfp_simd::select_row_packer<W-1,float>();
    for (int i=0;i<k;i++) for (int j=0;j<n;j+=16) {
        int tile=(i/32)*(n/32)+j/32;
        int r=(i%32)/16*32+(j%32)/16*16+i%16;
        auto* page=data+tile*(64+128*W);
        auto* bytes=page+64+r*(2*W);
        row(a+i*n+j,page+r,bytes);
        float step=page[r]?std::ldexp(1.f,int(page[r])-127-(W-2)):0.f;
        for (int lane=0;lane<16;lane++) {
            unsigned code=(bytes[lane*W/8]>>((lane*W)%8))&((1<<W)-1);
            int v=code&((1<<(W-1))-1);
            decoded[i*n+j+lane]=(code>>(W-1)?-v:v)*step;
        }
    }
}
}
extern "C" void quant(const float* x,int k,int n,int width,uint8_t* data,float* y) {
    if (width==2) convert<2>(x,k,n,data,y);
    if (width==4) convert<4>(x,k,n,data,y);
    if (width==8) convert<8>(x,k,n,data,y);
}
