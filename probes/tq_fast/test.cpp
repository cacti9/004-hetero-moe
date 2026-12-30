#include "fast.hpp"
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <vector>

extern "C" bool pairs(const uint8_t*, size_t, uint32_t*, size_t);
using Bytes = std::vector<uint8_t>;

static Bytes read(const std::string& path, size_t n) {
    FILE* fp = fopen(path.c_str(),"rb");
    assert(fp);
    Bytes v(n);
    assert(fread(v.data(),1,n,fp)==n && fgetc(fp)==EOF && !ferror(fp));
    fclose(fp);
    return v;
}

// Only after validation. Keep original stream immutable, derive a separate copy.
static unsigned retag(uint8_t* src) {
    unsigned changed=0;
    for (unsigned i=0; i<16; ++i) {
        auto f = src+56*(i/4);
        unsigned g=i%4;
        auto& r=f[4+g];
        for (unsigned j=0; j<4; ++j) {
            auto c=f+8+12*g+3*j;
            if (!((r>>(2*j))&3) && !(c[0]|c[1]|c[2])) {
                r |= 3u<<(2*j);
                changed += f[g]!=0;
            }
        }
    }
    return changed;
}

template<bool S, bool T>
static void check(const uint8_t* src,const uint32_t* ref) {
    std::array<uint32_t,82> dst;
    dst.fill(0xdecafbad);
    tq_fast::tile<S,T>(src,dst.data()+1);
    assert(dst.front()==0xdecafbad && dst.back()==0xdecafbad);
    assert(!memcmp(dst.data()+1,ref,320));
}

static void verify(const char* label, const Bytes& src, const Bytes& expected={}) {
    std::vector<uint32_t> ref(src.size()/224*80);
    assert(pairs(src.data(),src.size(),ref.data(),ref.size()*4));
    if (!expected.empty()) assert(expected.size()==ref.size()*4 && !memcmp(ref.data(),expected.data(),expected.size()));
    Bytes tagged(src);
    unsigned changed=0;
    for (size_t i=0; i<src.size()/224; ++i) {
        auto r=ref.data()+80*i;
        check<false,false>(src.data()+224*i,r);
        check<true,false>(src.data()+224*i,r);
        changed+=retag(tagged.data()+224*i);
        check<false,true>(tagged.data()+224*i,r);
        check<true,true>(tagged.data()+224*i,r);
    }
    printf("%s: %zu pages x 4 variants exact, %u zero rows with nonzero shared exponent\n",label,src.size()/224,changed);
}

int main() {
    for (auto name : {"gate","up","down"}) {
        std::string path=std::string(".scratch/T058/")+name;
        auto pages=read(path+".bfp2",11520*320);
        unsigned nt=!strcmp(name,"down") ? 160 : 72;
        Bytes pair_order(pages.size());
        for (unsigned i=0; i<11520; ++i) {
            unsigned k=i/nt, n=i%nt;
            unsigned p=2*((k/2)*nt+n)+k%2;
            memcpy(pair_order.data()+320*p,pages.data()+320*i,320);
        }
        verify(name,read(path+".tqpair",11520*224),pair_order);
    }
    Bytes x(448);
    uint32_t out[160];
    assert(!pairs(x.data(),0,out,640) && !pairs(x.data(),224,out,640) && !pairs(x.data(),448,out,639));
    for (auto [i,v] : std::array<std::pair<int,int>,6>{{{0,255},{0,6},{4,3},{8,243},{8,1},{447,255}}}) {
        x[i]=v;
        assert(!pairs(x.data(),448,out,640));
        x[i]=0;
    }
    puts("9 host negatives rejected");
    verify("all-zero",x);
    // All 256 tagged patterns, each with every code value in every active
    // row's three byte slots. Tail=0, nonempty must keep a nonzero code.
    Bytes exhaustive(256*244*224);
    for (unsigned tag=0; tag<256; ++tag) for (unsigned k=0; k<244; ++k) {
        for (unsigned i=0; i<16; ++i) {
            auto f=exhaustive.data()+224*(244*tag+k)+56*(i/4);
            unsigned g=i%4;
            f[g]=(i&1)?7:254;
            for (unsigned j=0; j<4; ++j) {
                unsigned t=(tag>>(2*j))&3;
                if (t==3) continue;
                f[4+g]|=t<<(2*j);
                auto c=f+8+12*g+3*j;
                if (k<243) memset(c,k,3);
                if (!t && (!k || k==243)) c[i%3]=1;
            }
        }
    }
    verify("patterns",exhaustive);
    Bytes random(4096*224);
    std::mt19937 rng(64);
    for (size_t pos=0; pos<random.size(); pos+=56) {
        auto f=random.data()+pos;
        for (unsigned g=0; g<4; ++g) {
            f[g]=7+rng()%248;
            for (unsigned j=0; j<4; ++j) if (rng()%4) {
                f[4+g]|=(rng()%3)<<(2*j);
                for (unsigned k=0; k<3; ++k) f[8+12*g+3*j+k]=rng()%243;
            }
        }
    }
    verify("random",random);
}
