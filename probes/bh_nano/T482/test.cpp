// CPU only. Links no device code or firmware. Never resolve/open a card.
#include "nano_plan.hpp"
#include "nano_validate.h" // shared, pure C++ bounds checker (no firmware linked)
#include "serial9.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <limits>
using namespace nano::detail;

template<class F> void rejects(F test) {
    try { test(); } catch (const std::exception &) { return; }
    assert(false);
}
void serial_policy() {
    using namespace p150_serial;
    constexpr auto key="BASALT_BH_SERIALS";
    unsetenv(key);
    rejects([] { requested(); });
    for (auto s : {"", "0,1", B, "0000040331924050,0000040331924050", "000004033192413D,0000040331924050"}) {
        setenv(key,s,1);
        rejects([] { requested(); });
    }
    setenv(key,A,1);
    assert(requested()==std::vector<std::string>{A});
    setenv(key,(std::string(A)+","+B).c_str(),1);
    assert((requested()==std::vector<std::string>{A,B}));
}
void layout() {
    static_assert(offsetof(BhMoeExpertEntry,weight)==32 && offsetof(BhMoeExpertEntry,tok_idx)==16);
    static_assert(offsetof(BhMoeExpertEntry,dram_delta_gu)==4 && offsetof(BhMoeExpertEntry,n_tok)==12);
    static_assert(pool_end==3536ull*1024*1024);
    for (unsigned which=0; which<2; ++which) {
        unsigned offset[8]={};
        unsigned row=0;
        const uint64_t base=BH_NANO_BASE+which*221184;
        for (unsigned t=0; t<120; ++t) {
            const unsigned ch=t%8;
            const auto r=bh_nano_run(t,which,1234+ch);
            assert(r.dram_coord==1234+ch && !r.input_offset && !r.reserved);
            assert(r.k==(which ? 4096 : 768) && r.format_flags==(BH_FMT_BFP4|(2u<<8)));
            assert(r.strips==(which ? unsigned(t<48) : (t<16?3u:2u)));
            assert(r.output_offset==(r.strips?row:0));
            assert(r.dram_addr==base+(r.strips?offset[ch]:0));
            assert(!(r.dram_addr%64));
            const uint32_t bytes=r.strips*bh_strip_dram_stride(BH_FMT_BFP4,r.k);
            row+=16*r.strips;
            offset[ch]+=bytes;
            for (unsigned slot=0; slot<BH_NANO_SLOTS; ++slot) {
                const auto addr=r.dram_addr+slot*BH_NANO_SLOT_BYTES;
                assert(addr==uint64_t(slot)*442368+r.dram_addr && addr+bytes<=pool_end);
            }
        }
        assert(row==(which?768:4096));
        for (auto end:offset) assert(end==221184);
    }
    const uint8_t dummy=0;
    const uint64_t start=BH_NANO_BASE, last=pool_end-442368;
    check_upload(7,last,&dummy,442368);
    check_upload(0,start,&dummy,pool_end-start);
    for (auto off:{start-1,start+1,last+64,pool_end,UINT64_MAX})
        rejects([&]{ check_upload(0,off,&dummy,442368); });
    for (size_t n:{size_t(0),size_t(1),size_t(884736),SIZE_MAX})
        rejects([&]{ check_upload(7,last,&dummy,n); });
    rejects([&]{ check_upload(8,last,&dummy,442368); });
    rejects([&]{ check_upload(0,last,nullptr,442368); });
}

void group() {
    uint16_t x[32*width]={};
    float y[32*width];
    int32_t ids[320]; float weights[320];
    unsigned calls=0;
    for (unsigned n=1;n<=32;++n) for (unsigned k=1;k<=10;++k) for (unsigned ord:{0u,1u,26u,27u})
    for (unsigned mode=0; mode<3; ++mode) {
        std::fill_n(y,32*width,-1.f);
        for (unsigned r=0;r<n;++r) for (unsigned j=0;j<10;++j) {
            unsigned pos=10*r+j;
            const bool pad=j>=(mode==2 ? 1+r%k : k);
            ids[pos]=pad ? -1 : int(511-(mode==1 ? pos : (j+r)%k));
            weights[pos]=pad ? 0.f : (int(pos)-128)*0.03125f;
        }
        unsigned row=0;
        execute(ord%2,ord,n,x,ids,weights,y,[&](const Packet &p,const uint16_t *input,float *out) {
            ++calls;
            const auto &h=p.header;
            assert(nano_fw::valid(h,p.entries,p.size()));
            assert(!nano_fw::valid(h,p.entries,p.size()-1));
            assert(h.num_tokens==std::min(8u,n-row));
            assert(h.num_experts>=1 && h.num_experts<=h.num_tokens*k);
            if (mode!=2) assert(h.num_experts==(mode?k*h.num_tokens:k));
            assert(h.k_in==768 && h.out_rows==768 && !h.flags && !h.swiglu_lim_bits && !h.reserved1 && !h.reserved2);
            assert(input==x+row*width && out==y+row*width);
            assert(p.input_bytes()==1536*h.num_tokens && p.output_bytes()==3072*h.num_tokens);
            assert(p.size()==32+96*h.num_experts && p.size()<=7712);
            bool visited[8][10]={}; bool seen[512]={};
            for (unsigned i=0;i<h.num_experts;++i) {
                const auto &e=p.entries[i];
                assert(e.run_gu==0 && e.run_dn==1 && !e.flags);
                assert(e.dram_delta_gu==e.dram_delta_dn && !(e.dram_delta_gu%442368));
                const unsigned slot=e.dram_delta_gu/442368;
                assert(slot/512==ord/2 && !seen[slot%512]);
                seen[slot%512]=true;
                assert(e.n_tok && e.n_tok<=h.num_tokens);
                for (unsigned j=0;j<16;++j) {
                    const unsigned b=e.tok_idx[j];
                    if (j>=e.n_tok) { assert(!b && e.weight[j]==0.f); continue; }
                    assert(b<h.num_tokens);
                    const unsigned off=10*(row+b);
                    unsigned a=0;
                    while (a<10 && ids[off+a]!=int(slot%512)) ++a;
                    assert(a<10 && !visited[b][a]);
                    visited[b][a]=true;
                    assert(!std::memcmp(weights+off+a,e.weight+j,sizeof(float)));
                }
            }
            for (unsigned r=0;r<h.num_tokens;++r) for (unsigned j=0;j<10;++j)
                assert(visited[r][j]==(ids[10*(row+r)+j]!=-1));
            std::fill_n(out,width*h.num_tokens,42.f);
            row+=h.num_tokens;
        });
        assert(n==row);
        for (unsigned i=0;i<32*width;++i) assert(y[i]==(i<n*width?42.f:-1.f));
    }
    std::printf("PASS grouped rows=1..32 k=1..10 modes=shared,unique,mixed ord=0,1,26,27 packets=%u\n",calls);
    for (unsigned i=0;i<320;++i) { ids[i]=i%10; weights[i]=1; }
    auto bad=[&](unsigned card=0,unsigned ordinal=0,unsigned n=32){
        rejects([&]{ execute(card,ordinal,n,x,ids,weights,y,[](auto&&...){assert(false);}); });
    };
    bad(1); bad(2); bad(0,28); bad(0,UINT32_MAX); bad(0,0,0); bad(0,0,33);
    for (int e:{-2,-1,8,512,INT32_MAX}) { ids[319]=e; bad(); }
    ids[319]=9;
    for (float w:{std::numeric_limits<float>::infinity(),std::numeric_limits<float>::quiet_NaN()}) {
        weights[319]=w; bad();
    }
    weights[319]=1;
    ids[318]=-1; weights[318]=0; bad();
    std::fill_n(ids+310,10,-1); std::fill_n(weights+310,10,0.f); bad();
}
int main() {
    serial_policy(); layout(); group();
    std::printf("PASS serial allowlist, all 7168 slots x 120 tiles x 2 runs, invalid routes/bounds, pool_end=%llu\n",
        (unsigned long long)pool_end);
}
