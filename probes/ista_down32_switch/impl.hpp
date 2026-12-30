#pragma once
#include "switch.hpp"
#include "/down32.hpp"
namespace lab259 {
static_assert(sizeof(down32::Packed)<=3072);
bool apply(const uint8_t* matrix,const float* h,float* y,int lo,int hi) noexcept {
    down32::Packed p;
    if (!down32::pack(p,h)) return false;
    for (int r=lo;r<hi;r++) {
        const float v=down32::dot(matrix+450*r,p);
        if (!std::isfinite(v)) return false;
        y[r]=v;
    }
    return true;
}
}
