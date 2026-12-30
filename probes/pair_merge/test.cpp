#include "page.hpp"
#include <bit>
#include <cassert>
#include <random>

extern "C" void merge(const unsigned* a,const unsigned* b,unsigned* z,const unsigned* args) {
    for (unsigned core=0;core<80;++core) {
        auto row=args+22*core;
        assert(row[3]==core);
        for (unsigned n=core;n<160;n+=80)
            pair_sum::page(a+n*128,b+n*128,z+n*256,[&](unsigned i){return row[i];});
    }
}
extern "C" void arithmetic() {
    using namespace pair_sum;
    std::mt19937 rng(122);
    auto bf=[&]()->unsigned { return ((80+rng()%95)<<7)|(rng()&32895); };
    auto w=[&]()->unsigned { return ((103+rng()%24)<<23)|(rng()&(one-1)); };
    auto fp=[](unsigned x){return std::bit_cast<float>(x);};
    auto bits=[](float x){return std::bit_cast<unsigned>(x);};
    for (unsigned i=0;i<1000000;++i) {
        unsigned a=bf(), b=bf(), u=w(), v=w();
        if (i%3==1) { b=a^32768; v=u^(1u<<(i%23)); }
        if (i%3==2) { u=0x3f800000; v=0x33800000; }
        float x=fp(a<<16)*fp(u), y=fp(b<<16)*fp(v);
        assert(term(a,u)==bits(x) && term(b,v)==bits(y));
        assert(add(term(a,u),term(b,v))==bits(x+y));
    }
    assert(term(1,w())==bad && term(0x7f80,w())==bad && term(bf(),0)==bad);
    assert(add(bad,0)==bad && add(one*127,sign|one*127)==0);
}
