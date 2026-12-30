#pragma once
// Integer binary32 subset for RV32; no FPU, libgcc or contraction assumed.
namespace pair_sum {
constexpr unsigned sign = 0x80000000u, one = 1u<<23, bad = 0x7fc00000u;
inline unsigned sig(unsigned a) { return one | (a & (one-1)); }
inline unsigned exponent(unsigned a) { return a>>23 & 255; }
inline unsigned rounded(unsigned s, unsigned e, unsigned m, unsigned shift) {
    unsigned q = m>>shift, half = 1u<<(shift-1);
    unsigned r = m & (2*half-1);
    return s | (((e-1)<<23) + q + (r>half || (r==half && (q&1))));
}
inline unsigned term(unsigned b, unsigned w) {
    unsigned e = b>>7 & 255, f = exponent(w);
    if (w<0x33800000u || w>0x3f800000u) return bad; // [2^-24,1]
    if (!(b&32767)) return 0;
    if (e<80 || e>174) return bad;
    unsigned p = (128+(b&127))*sig(w); // exact 8 x 24 bits
    unsigned carry = p>>31;
    return rounded((b<<16)&sign,e+f-127+carry,p,7+carry);
}
inline unsigned add(unsigned a, unsigned b) {
    if (a==bad || b==bad) return bad;
    if ((a&~sign)<(b&~sign)) { unsigned t=a; a=b; b=t; }
    if (!b) return a;
    unsigned e=exponent(a), d=e-exponent(b);
    if (d>26) return a;
    unsigned x=sig(a)<<3, y=sig(b)<<3;
    y=(y>>d) | ((y & ((1u<<d)-1))!=0); // guard, round, sticky
    if ((a^b)&sign) {
        x-=y;
        if (!x) return 0;
        while (x<(one<<3)) { x<<=1; --e; }
    } else {
        x+=y;
        if (x>=(one<<4)) { x=(x>>1)|(x&1); ++e; }
    }
    return rounded(a&sign,e,x,3);
}
// args[4..5] masks, [6:14] A weights, [14:22] B weights.
template<class Args>
inline void page(volatile const unsigned* a, volatile const unsigned* b,
                 volatile unsigned* out, Args arg) {
    for (unsigned t=0;t<8;++t) {
        bool ma=(arg(4)>>t)&1, mb=(arg(5)>>t)&1;
        unsigned wa=arg(6+t), wb=arg(14+t);
        for (unsigned f=0;f<2;++f) for (unsigned j=0;j<8;++j) {
            unsigned i=f*64+t*8+j;
            unsigned l=ma?a[i]:0, r=mb?b[i]:0;
            for (unsigned h=0;h<2;++h) {
                unsigned x=ma?term((l>>(16*h))&65535,wa):0;
                unsigned y=mb?term((r>>(16*h))&65535,wb):0;
                out[2*i+h]=add(x,y);
            }
        }
    }
}
}
