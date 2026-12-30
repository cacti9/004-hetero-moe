#include "expand.hpp"
#include <stddef.h>
extern "C" bool pairs(const uint8_t* in, size_t bytes, uint32_t* out, size_t capacity) {
    if (!bytes || bytes%448 || bytes/448 > capacity/640) return false;
    for (size_t i = 0; i < bytes/224; ++i)
        if (!tq::expand(in+224*i, out+80*i)) return false;
    return true;
}
