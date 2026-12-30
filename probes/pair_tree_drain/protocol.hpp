#pragma once
// Separate successor: same Args/ABI and tree, differing only in first B drain.
#include "../pair_tree/protocol.hpp"
namespace pair_tree_drain {
template<bool DrainFirst, class R>
void produce(R& r, const pair_tree::Args& a) {
    using namespace pair_tree;
    r.reserve_a(K);
    unsigned lo=a.rank*K/a.g, hi=(a.rank+1)*K/a.g;
    for(unsigned k=lo;k<hi;++k) { r.read_a(k,k); if((k-lo+1)%8==0) r.read_barrier(); }
    r.read_barrier();
    r.reserve_b(8);
    for(unsigned i=0;i<8;++i) r.read_b(i*NT+a.n,i);
    if constexpr (DrainFirst) r.read_barrier();
    tree(r,a,0,1);
    if constexpr (!DrainFirst) r.read_barrier();
    for(unsigned q=1;q<a.g;++q) {
        unsigned p=(a.rank+q)%a.g, end=(p+1)*K/a.g;
        for(unsigned k=p*K/a.g;k<end;) {
            unsigned m=end-k; if(m>32) m=32;
            r.pull(p,k,m); r.read_barrier(); k+=m;
        }
    }
    tree(r,a,2,3);
    r.push_a(K); r.push_b(8);
    for(unsigned base=8;base<K;base+=8) {
        r.reserve_b(8);
        for(unsigned i=0;i<8;++i) r.read_b((base+i)*NT+a.n,i);
        r.read_barrier(); r.push_b(8);
    }
}
}
