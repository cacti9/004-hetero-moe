#pragma once
#include <stdint.h>

// Little endian. One validated 224-byte tile to 80 aligned words. Non-overlapping.
// No validation here! Only host code may select Tagged=true after retagging.
namespace tq_fast {
constexpr uint32_t decode(unsigned x) {
    uint32_t w = 0;
    for (unsigned i=0; i<5; ++i, x/=3) {
        unsigned t = x%3;
        w |= (t | (t>>1)) << (2*i);
    }
    return w;
}
template<unsigned Shift> struct Table {
    uint32_t v[243]{};
    constexpr Table() {
        for (unsigned i=0; i<243; ++i) v[i] = decode(i)<<Shift;
    }
};
template<unsigned Shift> inline constexpr Table<Shift> lut{};

// Tagged only: 3 means an empty row (necessarily zero tail).
// Pack tails between the four exponent-replication bits.
struct Meta {
    uint32_t v[256]{};
    constexpr Meta() {
        for (unsigned i=0; i<256; ++i)
            for (unsigned j=0; j<4; ++j) {
                unsigned t = (i>>(2*j))&3;
                if (t!=3) v[i] |= (1u<<(8*j)) | ((t | (t>>1))<<(j==3 ? 9 : 1+2*j));
            }
    }
};
inline constexpr Meta meta{};

template<bool Shifted, bool Tagged>
inline void group(const uint8_t* __restrict c, unsigned e, uint32_t r,
                  uint32_t* __restrict ex, uint32_t* __restrict words) {
    uint32_t keep = 0;
    if constexpr (Tagged) {
        r = meta.v[r];
        keep = r & 0x01010101u;
    } else {
        r |= (r>>1)&0x55u;
    }
    #pragma GCC unroll 4
    for (unsigned j=0; j<4; ++j) {
        uint32_t a = lut<0>.v[c[3*j]];
        uint32_t b = lut<Shifted?10:0>.v[c[3*j+1]] << (Shifted?0:10);
        uint32_t d = lut<Shifted?20:0>.v[c[3*j+2]] << (Shifted?0:20);
        unsigned pos = Tagged ? (j==3 ? 9 : 1+2*j) : 2*j;
        uint32_t tail = (r<<(30-pos)) & 0xc0000000u;
        uint32_t w = a|b|d|tail;
        words[j] = w;
        if constexpr (!Tagged) keep |= uint32_t(w!=0)<<(8*j);
    }
    *ex = keep*e;
}

template<bool Shifted=false, bool Tagged=false>
inline void tile(const uint8_t* __restrict src, uint32_t* __restrict dst) {
    for (unsigned f=0; f<4; ++f) {
        const uint8_t* p = src+56*f;
        #pragma GCC unroll 4
        for (unsigned g=0; g<4; ++g)
            group<Shifted,Tagged>(p+8+12*g,p[g],p[4+g],dst+4*f+g,dst+16+16*f+4*g);
    }
}
}
