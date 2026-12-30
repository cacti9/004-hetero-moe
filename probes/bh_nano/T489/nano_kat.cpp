// SPDX-License-Identifier: Apache-2.0
// Synthetic, destructive high-slot KAT. N1: compile only; run ONLY the CPU_ONLY build.
#include "bh_gsq_quant.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <limits>
#include <stdexcept>
#include <string>
#ifdef CPU_ONLY
#include "../T482/nano_plan.hpp"
#else
#include "nano_device.hpp"
#include "serial9.hpp"
#include <charconv>
#include <csignal>
#include <sys/file.h>
#include <sys/resource.h>
#endif

namespace {
using namespace bh_gsq;
constexpr unsigned K=768, H=4096, routes=10, channels=8, stride=442368;
constexpr std::array<unsigned,8> sizes{1,2,4,8,17,32,8,8};
constexpr auto ids=[] {
    std::array<int32_t,80> a{511,0,1,7,16,63,127,128,255,256,383,480,510};
    for(unsigned i=13;i<a.size();++i) a[i]=i+280;
    return a;
}();
// First-seen grouped entries (0,2,4,...) alternate with singleton entries.
// Group 0 is shared across all rows; group 2 sees only rows 0 and 7.
constexpr unsigned mixed[8][10]={
    {0,1,2,3,4,5,6,7,8,9},
    {0,4,10,11,12,13,14,15,16,17},
    {0,6,18,19,20,21,22,23,24,25},
    {0,8,10,12,26,27,28,29,30,31},
    {0,14,16,18,32,33,34,35,36,37},
    {0,20,22,24,26,28,38,39,40,41},
    {0,30,32,34,36,38,40,4,6,42},
    {0,2,42,6,8,12,16,20,26,43},
};
static_assert(BH_NANO_SLOT_BYTES==stride && BH_NANO_BASE==(512u<<20) && BH_NANO_SLOTS==7168);
constexpr uint64_t address(unsigned slot) { return BH_NANO_BASE+uint64_t(slot)*stride; }
static_assert(address(7168)<(4080ull<<20));
const char* stage="args";
void check(bool ok,const char* msg) { if(!ok) throw std::runtime_error(msg); }

// One signed permutation term per W1 row and eight per W2 row, spanning
// all K chunks and all 4096 hidden lanes. Powers of two survive BFP4 exactly.
struct Term { unsigned col; float value; };
Term term(unsigned id, bool down, unsigned row, unsigned j) {
    unsigned i=down ? row*8+j : row;
    unsigned col=(193*i+37*id+17)%(down ? H : K);
    unsigned b=(i+1789*id+9)*0x9e3779b9u; b^=b>>16;
    return {col,(b&1 ? -1.f:1.f)*(b&2 ? .5f:1.f)*(down ? 1.f/256 : 1.f)};
}
using Bytes=std::vector<uint8_t>;
using Image=std::array<Bytes,channels>;
Image pack(unsigned id) {
    Image img;
    for(auto& ch:img) ch.reserve(stride);
    for(bool down:{false,true}) {
        unsigned k=down ? H:K, row=0;
        std::vector<float> w(16*k), decoded(w.size());
        for(unsigned t=0;t<(down ? 48u:120u);++t) {
            auto& ch=img[t%8];
            for(unsigned s=0; s<(down ? 1u : (t<16 ? 3u:2u)); ++s,row+=16) {
                std::fill(w.begin(),w.end(),0.f);
                for(unsigned r=0;r<16;++r) for(unsigned j=0;j<(down ? 8u:1u);++j) {
                    auto a=term(id,down,row+r,j);
                    w[r*k+a.col]=a.value;
                }
                auto p=pack_strip_bfp4(w.data(),k,true);
                check(p.size()==(down ? 36864u:6912u),"bad strip");
                unpack_strip(p.data(),BH_FMT_BFP4,k,decoded.data());
                check(decoded==w,"inexact BFP4 fixture");
                ch.insert(ch.end(),p.begin(),p.end());
            }
        }
        check(row==(down ? K:H),"bad strips");
        for(auto& ch:img) check(ch.size()==(down ? stride:stride/2),"bad channel");
    }
    return img;
}
float hidden(float x) {
    float v=x<=0 ? 0.f : 16.f*std::tanh(x/16.f);
    return v*v;
}
struct Case {
    unsigned n;
    std::vector<uint16_t> x;
    std::vector<int32_t> experts;
    std::vector<float> weights,ref;
    unsigned mode;
    explicit Case(unsigned rows,unsigned kind):n(rows),x(n*K),experts(n*routes),weights(n*routes),ref(n*K),mode(kind) {
        std::array<float,H> h;
        for(unsigned r=0;r<n;++r) {
            for(unsigned c=0;c<K;++c) {
                unsigned u=(c+1087*r+317*n+1)*0x85ebca6bu; u^=u>>13;
                x[r*K+c]=f32_to_bf16((u&32 ? -1.f:1.f)*(1+(u&31)));
            }
            for(unsigned j=0;j<routes;++j) {
                unsigned ix=r*routes+j;
                unsigned index=mode==1 ? ix : mode==2 ? mixed[r][j] : j ? 1+(r*5+j-1)%12 : 0;
                int32_t id=experts[ix]=ids[index];
                for(unsigned a=r*routes;a<ix;++a) check(experts[a]!=id,"duplicate route");
                // Already scaled; intentionally neither unit-sum nor BF16 weights.
                float weight=weights[ix]=.0713f+.0137f*((r+7*j)%11);
                for(unsigned i=0;i<H;++i) {
                    auto a=term(id,false,i,0);
                    h[i]=hidden(a.value*bf16_to_f32(x[r*K+a.col]));
                }
                for(unsigned i=0;i<K;++i) {
                    float v=0;
                    for(unsigned q=0;q<8;++q) {
                        auto a=term(id,true,i,q);
                        v+=a.value*h[a.col];
                    }
                    ref[r*K+i]+=weight*v;
                }
            }
        }
    }
    void compare(const std::vector<float>& y) const {
        double worst=0,peak=0;
        for(unsigned r=0;r<n;++r) {
            double norm=0,err=0,mx=0;
            unsigned lane=0;
            for(unsigned i=r*K;i<(r+1)*K;++i) {
                if(!std::isfinite(y[i])) throw std::runtime_error("nonfinite index="+std::to_string(i));
                double a=ref[i],d=y[i]-a;
                norm+=a*a; err+=d*d;
                if(std::abs(d)>mx) { mx=std::abs(d); lane=i; }
            }
            check(std::isfinite(norm) && norm>1,"degenerate reference");
            double rel=std::sqrt(err/norm), p=mx/std::sqrt(norm/K);
            if(rel>.03 || p>.15) throw std::runtime_error("row="+std::to_string(r)+" rel_L2="+std::to_string(rel)+
                " peak_over_rms="+std::to_string(p)+" index="+std::to_string(lane)+" expected="+std::to_string(ref[lane])+" actual="+std::to_string(y[lane]));
            worst=std::max(worst,rel); peak=std::max(peak,p);
        }
        std::fprintf(stderr,"T=%u lanes=%u worst_row_rel_L2=%.9g peak_over_rms=%.9g\n",n,n*K,worst,peak);
    }
};
struct Fixture {
    std::vector<Case> cases;
    std::vector<Image> images;
    Fixture() {
        for(unsigned i=0;i<sizes.size();++i) cases.emplace_back(sizes[i],i<6 ? 0 : i-5);
        for(auto id:ids) images.push_back(pack(id));
    }
};

template<class Device> void exercise(Device& d,const Fixture& f,unsigned card) {
    unsigned ordinal=26+card;
    try {
        stage="init"; d.init();
        stage="workers"; d.workers();
        stage="upload";
        for(unsigned i=0;i<ids.size();++i) {
            unsigned slot=(ordinal/2)*512+ids[i];
            check(slot<7168,"slot");
            for(unsigned ch=0;ch<channels;++ch) d.write(ch,address(slot),f.images[i][ch]);
        }
        for(const Case& c:f.cases) {
            std::fprintf(stderr,"run ordinal=%u T=%u%s\n",ordinal,c.n,
                c.mode==1 ? " disjoint80" : c.mode==2 ? " mixed44" : "");
            std::vector<float> y(c.n*K,std::numeric_limits<float>::quiet_NaN());
            stage="run"; d.run(ordinal,c,y.data());
            stage="post-workers"; d.workers();
            stage="compare"; c.compare(y);
        }
    } catch(...) {
        std::fprintf(stderr,"failure at %s; attempting park, not certified\n",stage);
        d.park(); throw;
    }
    stage="park"; d.park();
}
#ifdef CPU_ONLY
// Independent dense decode of the first command via actual ABI offsets, not term().
void dense_test(const Fixture& f) {
    const Case& c=f.cases.front();
    std::vector<float> x(K),h(H),y(K),w(16*H);
    std::transform(c.x.begin(),c.x.end(),x.begin(),bf16_to_f32);
    for(unsigned j=0;j<routes;++j) {
        check(c.experts[j]==ids[j],"unexpected first row");
        for(unsigned dn=0;dn<2;++dn) for(unsigned t=0;t<120;++t) {
            auto run=bh_nano_run(t,dn,t%8);
            for(unsigned s=0;s<run.strips;++s) {
                unsigned bytes=bh_strip_bytes(BH_FMT_BFP4,run.k);
                unsigned off=run.dram_addr-BH_NANO_BASE+s*bytes;
                check(off<=stride-bytes,"offset");
                unpack_strip(f.images[j].at(run.dram_coord).data()+off,BH_FMT_BFP4,run.k,w.data());
                for(unsigned r=0;r<16;++r) {
                    unsigned i=run.output_offset+s*16+r;
                    float sum=0;
                    for(unsigned k=0;k<run.k;++k) sum+=w[r*run.k+k]*(dn ? h:x).at(k);
                    if(dn) y.at(i)+=sum*c.weights[j];
                    else h.at(i)=hidden(sum);
                }
            }
        }
    }
    for(unsigned i=0;i<K;++i) check(std::abs(c.ref[i]-y[i])<1e-6f,"dense vs sparse");
}
// Verify the two stress cases through the same packetizer used by T482.
void packet_test(const Case& c) {
    std::vector<float> y(c.n*K);
    unsigned packets=0;
    nano::detail::execute(1,27,c.n,c.x.data(),c.experts.data(),c.weights.data(),y.data(),
        [&](const nano::detail::Packet& p,const uint16_t*,float*) {
            ++packets;
            check(p.header.num_tokens==8 && p.header.num_experts==(c.mode==1 ? 80u:44u),"packet size");
            for(unsigned i=0;i<p.header.num_experts;++i) {
                auto& e=p.entries[i];
                check(e.dram_delta_gu==(6656u+ids[i])*stride && e.dram_delta_dn==e.dram_delta_gu,"slot order");
                check(e.n_tok && (e.n_tok==1)==(c.mode==1 || i%2),"alternation");
                if(c.mode==2) {
                    if(i==0) check(e.n_tok==8,"high shared");
                    if(i==2) check(e.n_tok==2 && e.tok_idx[0]==0 && e.tok_idx[1]==7,"sparse 0,7");
                    if(i==43) check(e.tok_idx[0]==7,"singleton 7");
                }
            }
        });
    check(packets==1,"unexpected split");
}
struct Mock {
    int fault,parks=0,checks=0,writes=0,runs=0;
    void init() {}
    void workers() { if(++checks==2 && fault==4) throw std::runtime_error("worker"); }
    void write(unsigned ch,uint64_t off,const Bytes& b) {
        check(off==address(6656+ids.at(writes/8)) && ch==unsigned(writes%8) && b.size()==stride,"upload"); ++writes;
    }
    void run(unsigned o,const Case& c,float* y) {
        check(o==27 && c.n==sizes.at(runs++) && writes==640,"dispatch");
        if(fault==1) throw std::runtime_error("timeout");
        std::copy(c.ref.begin(),c.ref.end(),y);
        if(fault==2) y[K-1]=std::numeric_limits<float>::infinity();
        if(fault==3) y[K-1]+=1;
        if(fault==6) for(unsigned i=0;i<c.ref.size();++i) y[i]*=.96f;
    }
    void park() { ++parks; if(fault==5) throw std::runtime_error("park"); }
};
#else
struct Silicon {
    BlackholeDevice d;
    explicit Silicon(unsigned card):d(card,true) {}
    void init() { nano::init(d); }
    void workers() { check(d.usable_tiles()==120,"tile count"); d.check_workers(); }
    void write(unsigned ch,uint64_t off,const Bytes& b) { d.write_dram(ch,off,b.data(),b.size()); }
    void run(unsigned o,const Case& c,float* y) {
        nano::run(d,o,c.n,c.x.data(),c.experts.data(),c.weights.data(),y);
    }
    void park() { d.park(); }
};
void locked(const std::string& arg,const char* path) {
    int fd=-1;
    auto [p,ec]=std::from_chars(arg.data(),arg.data()+arg.size(),fd);
    struct stat s{},t{};
    check(ec==std::errc() && p==arg.data()+arg.size() && fd>2 && !::fstat(fd,&s) && !::lstat(path,&t) &&
          S_ISREG(s.st_mode) && s.st_dev==t.st_dev && s.st_ino==t.st_ino && !::flock(fd,LOCK_EX|LOCK_NB),"missing supervisor lock");
}
#endif
}
#ifdef CPU_ONLY
int main() {
    check(hidden(-4)==0 && hidden(0)==0 && std::abs(hidden(16)-148.48657f)<.001f,"softcap");
    Fixture f;
    dense_test(f);
    packet_test(f.cases[6]); packet_test(f.cases[7]);
    const char* expected[]={"park","run","compare","compare","post-workers","park","compare"};
    for(int i=0;i<=6;++i) {
        Mock m{i}; bool failed=false;
        try { exercise(m,f,1); } catch(const std::runtime_error&) { failed=true; }
        check(failed==bool(i) && m.parks==1 && std::string(stage)==expected[i],"failure/park guard");
        if(!i) check(m.checks==9 && m.runs==8,"missing tests");
    }
    std::puts("PASS CPU only: BFP4, softcap, 8 batches, disjoint80, mixed44, timeout, nonfinite, lane, workers, park, scaling");
}
#else
int main(int argc,char** argv) try {
    check(argc==7 && std::string(argv[1])=="--locked" && ::getuid()!=0 && ::geteuid()!=0,"supervisor required");
    std::string which=argv[6]; check(which=="A" || which=="B","card");
    unsigned card=which=="B";
    struct rlimit zero{}; check(!::setrlimit(RLIMIT_CORE,&zero),"core limit");
    for(int sig:{SIGINT,SIGTERM,SIGHUP}) check(std::signal(sig,SIG_IGN)!=SIG_ERR,"signals");
    stage="locks"; locked(argv[2],LOCK21); locked(argv[3],LEGACY21);
    stage="binding";
    check(p150_serial::requested()==std::vector<std::string>{p150_serial::A,p150_serial::B},"both serials required");
    const auto bound=p150_serial::resolve(card);
    check(bound.path==argv[4] && bound.bdf==argv[5],"changed binding");
    stage="reference"; Fixture f;
    stage="open";
    {
        check(p150_serial::resolve(card)==bound,"changed binding");
        Silicon dev(card);
        check(p150_serial::resolve(card)==bound,"changed binding");
        exercise(dev,f,card);
    }
    stage="close"; check(p150_serial::resolve(card)==bound,"changed binding");
    std::printf("PASS nano serial=%s ordinal=%u workers=120 slot=7167 T=1,2,4,8,17,32,8,8 stress=disjoint80,mixed44 lanes=61440\nBH parked all opened cards\n",bound.serial.c_str(),26+card);
    return 0;
} catch(const std::exception& e) { std::fprintf(stderr,"FAIL stage=%s: %s\n",stage,e.what()); return 1; }
#endif
