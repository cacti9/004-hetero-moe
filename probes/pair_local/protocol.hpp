#pragma once
#include "../pair_tree/protocol.hpp"
// CPU protocol sketches using T241 Args and reader operations. No peer operations.
namespace pair_local {
using namespace pair_tree;
template<bool Whole, class R> void produce(R& r, const Args& a) {
    if constexpr (Whole) {
        r.reserve_a(K);
        for (unsigned k=0;k<K;++k) {
            r.read_a(k,k);
            if ((k+1)%8==0) r.read_barrier();
        }
        // Match drain-first publication: first B is drained before either CB is pushed.
        r.reserve_b(8);
        for (unsigned i=0;i<8;++i) r.read_b(i*NT+a.n,i);
        r.read_barrier(); r.push_a(K); r.push_b(8);
    }
    for (unsigned base=Whole?8:0;base<K;base+=8) {
        if constexpr (!Whole) {
            r.reserve_a(8);
            for(unsigned i=0;i<8;++i) r.read_a(base+i,i);
        }
        r.reserve_b(8);
        for(unsigned i=0;i<8;++i) r.read_b((base+i)*NT+a.n,i);
        r.read_barrier();
        if constexpr (!Whole) r.push_a(8);
        r.push_b(8);
    }
}
}
