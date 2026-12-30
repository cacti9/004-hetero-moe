#pragma once
// Shared scalar layout primitive. The parent binds a validated nonempty 8-bit
// mask and expert-local owner n in [0,160). One 512 B Y tile per owner.
namespace compact {
static_assert(sizeof(unsigned)==4);
template<class Input, class Output, class Submit>
inline void writer(Input tile, Output scratch, unsigned mask, unsigned n, Submit submit) {
    unsigned j=0;
    for(unsigned t=0;t<8;++t) if(mask & (1u<<t)) {
        for(unsigned i=0;i<8;++i) {
            scratch[j*16+i]   = tile[t*8+i];
            scratch[j*16+i+8] = tile[64+t*8+i];
        }
        ++j;
    }
    // Submit only after filling all disjoint slices, with no reuse until fence.
    for(unsigned k=0;k<j;++k) submit(160*k+n,64*k);
}
}
