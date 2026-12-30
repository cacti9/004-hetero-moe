// Trusted, aligned little-endian [N,K] page, 544 bytes: 32 prebiased
// scales and 512 packed FP4 bytes in face order. No target-specific API.
using B = unsigned char;
using H = unsigned short;
using U = unsigned;
static_assert(sizeof(U)==4 && sizeof(H)==2);

#if !defined(BF_ONLY) && !defined(DIRECT_ONLY)
extern "C" void bfp(const B* __restrict src, const H* __restrict lut,
                    H* __restrict dst) {
    // Scale bytes prebiased to S+2. Copy each set of 16 to both K faces.
    for (U j=0;j<2;++j) {
#pragma clang loop unroll(full)
        for (U i=0;i<8;++i) {
            U b=16*j+2*i;
            H ex=src[b] | (U(src[b+1])<<8);
            dst[16*j+i]=ex;
            dst[16*j+8+i]=ex;
        }
    }
    for (U i=0;i<512;i+=32) {
#pragma clang loop unroll(full)
        for (U j=0;j<32;++j) dst[32+i+j]=lut[src[32+i+j]];
    }
}
#endif

#if !defined(BFP_ONLY) && !defined(DIRECT_ONLY)
extern "C" void bf(const B* __restrict src, const U* __restrict banks,
                   U* __restrict dst) {
    for (U row=0;row<32;++row) {
        U n = (row/16)*256+(row%16)*8;
        const U* lut=banks+(src[row]-121u)*256;
#pragma clang loop unroll(full)
        for (U half=0;half<2;++half) {
#pragma clang loop unroll(full)
            for (U j=0;j<8;++j) {
                U i=n+128*half+j;
                dst[i]=lut[src[32+i]];
            }
        }
    }
}
#endif

#if !defined(BFP_ONLY) && !defined(BF_ONLY)
// Non-transpose alternative, [K,N] payload. Two face-column exponents
// followed by 16 bank IDs for the corresponding adjacent column pairs.
extern "C" void direct(const B* __restrict src, const H* __restrict banks,
                       H* __restrict dst) {
    for (U j=0;j<2;++j) {
        H ex=src[j]*257u;
#pragma clang loop unroll(full)
        for (U i=0;i<8;++i) dst[j*8+i]=dst[16+j*8+i]=ex;
    }
    for (U col=0;col<16;++col) {
        U pair=(col/8)*128+(col%8);
        const H* lut=banks+src[2+col]*256u;
#pragma clang loop unroll(full)
        for (U r=0;r<32;++r) {
            U i=pair+8*r+(r/16)*128;
            dst[32+i]=lut[src[32+i]];
        }
    }
}
#endif
