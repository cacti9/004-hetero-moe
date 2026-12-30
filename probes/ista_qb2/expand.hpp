#pragma once
#include <stdint.h>

namespace tq {
// Little-endian destination: 64 exponent bytes then 64 packed face-row words.
constexpr uint32_t trits(unsigned b) {
    uint32_t v = 0;
    for (unsigned i = 0; i < 5; ++i, b /= 3) v |= ((b % 3 == 2) ? 3u : b % 3) << (2*i);
    return v;
}
struct Table {
    uint32_t v[243]{};
    constexpr Table() { for (unsigned i = 0; i < 243; ++i) v[i] = trits(i); }
};
inline constexpr Table lut{};

// Four 56-byte faces in Metalium face order. Discard entire output on false.
inline bool expand(const uint8_t* src, uint32_t* dst) {
    for (unsigned i = 0; i < 16; ++i) {
        const uint8_t* f = src + 56*(i/4);
        unsigned g = i%4;
        unsigned e = f[g], rem = f[4+g];
        if (e == 255 || (e && e < 7)) return false;
        for (unsigned j = 0; j < 4; ++j, rem >>= 2) {
            const uint8_t* c = f + 8 + 12*g + 3*j;
            unsigned last = rem & 3;
            if (last == 3 || c[0] >= 243 || c[1] >= 243 || c[2] >= 243) return false;
            uint32_t w = lut.v[c[0]] | (lut.v[c[1]] << 10) | (lut.v[c[2]] << 20)
                        | ((last == 2 ? 3u : last) << 30);
            if (w && !e) return false;
            dst[16+4*i+j] = w;
            if (!j) dst[i] = 0;
            if (w) dst[i] |= e << (8*j); // canonicalize an all-zero face row
        }
    }
    return true;
}
}
