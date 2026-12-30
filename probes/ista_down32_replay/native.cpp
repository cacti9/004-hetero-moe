// Single-row native T003 CPU front and down, or T254 K32 down. No engine.
#include "basalt/kernels/cpu/iq_avx512.hpp"
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <immintrin.h>
#include DOWN_HEADER

extern "C" int compare(const uint8_t* w, const float* x, float* h, float* y, float* alt) {
    using namespace basalt::kernels::cpu;
    constexpr int n=5120, k=2304, gu=n/256*50, row=k/256*50;
    static_assert(sizeof(block_iq1_s)==50 && gu*k==row*n && row*n*3==6912000);
    block_q8_K q[n/256];
    const void* activation[]={q};
    quantize_q8_K_avx512(x,q,n);
    iq1s_512_gu_rows(w,gu,gu*k,n,1,1,false,10,activation,1,&h,0,k);
    quantize_q8_K_avx512(h,q,k);
    w+=2*gu*k;
    iq1s_512_rows(w,row,k,activation,1,&y,0,n);
    down32::Packed p;
    if (!down32::pack(p,h)) return 0;
    for (int i=0;i<n;++i) alt[i]=down32::dot(w+i*row,p);
    return 1;
}
