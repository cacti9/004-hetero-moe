#pragma once

namespace gate_reader {
inline constexpr unsigned a_page = 512, b_page = 320;
template <unsigned Arm> inline constexpr unsigned group = Arm == 2 ? 4 : 1;

// Whole-CB groups only: reserve/publish both input CBs at their ring base;
// producer and consumer step by exactly the configured capacity, never over wrap.
template <unsigned Arm, class R> inline void produce(R& r, unsigned kt, unsigned nt, unsigned n) {
    static_assert(Arm < 3);
    constexpr unsigned g = group<Arm>;
    for (unsigned base = 0; base < kt; base += g) {
        r.reserve_a(g);
        if constexpr (Arm == 0) {
            r.read_a(base, 0);
            r.barrier(); r.push_a(1);
            r.reserve_b(1);
            r.read_b(base * nt + n, 0);
            r.barrier(); r.push_b(1);
        } else {
            r.reserve_b(g);
            for (unsigned i = 0; i < g; ++i) {
                r.read_a(base + i, i);
                r.read_b((base + i) * nt + n, i);
            }
            r.barrier(); r.push_a(g); r.push_b(g);
        }
    }
}

template <unsigned Arm, unsigned Kt, class C> inline void consume(C& c) {
    static_assert(Arm < 3 && (Kt == 8 || Kt == 160));
    constexpr unsigned g = group<Arm>;
    static_assert(Kt % g == 0);
    for (unsigned base = 0; base < Kt; base += g) {
        c.wait_a(g); c.wait_b(g);
        for (unsigned i = 0; i < g; ++i) c.multiply(i);
        c.pop_a(g); c.pop_b(g);
    }
}
} // namespace gate_reader
