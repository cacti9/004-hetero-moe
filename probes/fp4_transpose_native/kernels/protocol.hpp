#pragma once

namespace gate_overlap {
inline constexpr unsigned a_page=512;
template<unsigned bits> inline constexpr unsigned b_page=64+128*bits;
template <unsigned Arm> inline constexpr unsigned group=Arm==2 ? 8 : 4;
template <unsigned Arm> inline constexpr unsigned depth=Arm==0 ? 4 : 8;

// Legal callers provide Kt divisible by the capacity in both phases. Each
// reserve/push/pop is g contiguous pages and g divides capacity. The two
// distinct L1 rings need not advance together between the separate CB calls.
template <unsigned Arm, class R> inline void produce(R& r,unsigned kt,unsigned nt,unsigned n) {
    static_assert(Arm<3);
    constexpr unsigned g=group<Arm>;
    static_assert(depth<Arm> % g==0);
    for (unsigned base=0;base<kt;base+=g) {
        r.reserve_a(g); r.reserve_b(g);
        for (unsigned i=0;i<g;++i) {
            r.read_a(base+i,i);
            r.read_b((base+i)*nt+n,i);
        }
        r.barrier(); r.push_a(g); r.push_b(g);
    }
}

template <unsigned Arm, unsigned Kt, class C> inline void consume(C& c) {
    static_assert(Arm<3 && (Kt==72 || Kt==160));
    constexpr unsigned g=group<Arm>;
    static_assert(Kt%depth<Arm> ==0);
    for (unsigned base=0;base<Kt;base+=g) {
        c.wait_a(g); c.wait_b(g);
        for (unsigned i=0;i<g;++i) c.multiply(i);
        c.pop_a(g); c.pop_b(g);
    }
}
} // namespace gate_overlap
