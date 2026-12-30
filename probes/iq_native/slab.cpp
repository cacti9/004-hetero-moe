// Trusted LE IQ1_S slab -> eight consecutive 32x32 BF16 B pages.
// Disjoint buffers. Host rejects nonfinite d and checks LUT/lengths.
using U = unsigned;
using H = unsigned short;
static_assert(sizeof(U)==4 && sizeof(H)==2);

// Exact magnitude = m * 2^(e-28), e = max(1, half exponent).
// m < 2^19. Normalize the leading one to bit 23, include it in
// the exponent via addition, and round the discarded 16 bits to even.
static inline U rounded(U m, U e) {
    U nz = U(m!=0);
    U sh = __builtin_clz(m + 1 - nz) - 8;
    U norm = m << sh;
    U mant = (norm + 32767 + ((norm>>16)&1)) >> 16;
    return (((e + 121 - sh)<<7) + mant) & (0u-nz);
}

extern "C" void slab(const H* __restrict src, const H* __restrict lut,
                     H* __restrict dst) {
    for (U g=0; g<8; ++g) {
        for (U n=0; n<32; ++n) {
            U d = src[n];
            U i = 32*g+n;
            U h = src[32+i];
            U e = (d>>10)&31;
            U scaled = ((d&1023) + (U(e!=0)<<10)) * (((h>>11)&14)+1);
            e += U(e==0);
            U sign = d&32768;
            U flip = h>>15;
            H p[3]; // lanes -1, 0, +1 shifted by +/-1/8, then scaled
            p[0] = (sign^32768) | rounded(scaled*(7+2*flip), e);
            p[1] = (sign^(flip<<15)) | rounded(scaled, e);
            p[2] = sign | rounded(scaled*(9-2*flip), e);
            U lo = src[288+2*i] | (U(src[289+2*i])<<16);
            H* col = dst + 1024*g + (n/16)*256 + n%16;
#pragma GCC unroll 4
            for (U j=0; j<4; ++j) {
                U idx = ((lo>>(8*j))&255) | (((h>>(3*j))&7)<<8);
                U pat = lut[idx];
#pragma GCC unroll 8
                for (U l=0; l<8; ++l) {
                    col[(j/2)*512+(j%2)*128+l*16] = p[(pat>>(2*l))&3];
                }
            }
        }
    }
}
