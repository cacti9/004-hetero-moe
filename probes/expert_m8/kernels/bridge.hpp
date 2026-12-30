#pragma once
// All offsets are bytes. Compact two 8x16 faces occupy the top halves
// of the first two 16x16 faces in a full tile.
namespace bridge {
constexpr unsigned half = 256;
template<class Copy> inline void faces(Copy copy) {
    copy(0u, 0u);
    copy(half, 2*half);
}
template<class Zero> inline void padding(Zero zero) {
    zero(half); zero(3*half);
    for (unsigned i=4; i<8; ++i) zero(i*half);
}
}
