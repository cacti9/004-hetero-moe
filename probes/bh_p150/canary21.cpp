// SPDX-License-Identifier: Apache-2.0
// One cold first command per process. No model files, daemon or persistent firmware.
#include "bh_gsq_device.h"
#include "bh_gsq_quant.h"
#include "serial9.hpp"
#include "brisc_bh_gsq.inc"
#include <algorithm>
#include <array>
#include <cmath>
#include <csignal>
#include <sys/file.h>
#include <sys/resource.h>

namespace {
using namespace bh_gsq;
constexpr unsigned K=5120, H=576;
constexpr uint32_t fmt=BH_FMT_BFP4;
using Row=std::array<uint16_t,K>;
const char *stage="arguments";
void enter(const char *s) { stage=s; std::fprintf(stderr,"stage=%s\n",stage); }
void require(bool ok,const std::string& msg) { if (!ok) throw std::runtime_error(msg); }

// A signed permutation with powers of two gives nonzero, exactly representable
// coefficients in every strip. Vary sign and magnitude even within each face.
unsigned col(unsigned i,unsigned k) { return (193*i+17)%k; }
float coef(unsigned i) {
    unsigned z=0x9e3779b9u*(i+1); z^=z>>16;
    return (z&1 ? -1.f:1.f)*(z&2 ? .5f:1.f);
}
std::vector<uint8_t> matrix(unsigned rows,unsigned k) {
    std::vector<float> w(16*k);
    std::vector<uint8_t> packed;
    packed.reserve(rows/16*bh_strip_bytes(fmt,k));
    for (unsigned i=0;i<rows;i+=16) {
        std::fill(w.begin(),w.end(),0.f);
        for (unsigned j=0;j<16;++j) w[j*k+col(i+j,k)]=coef(i+j);
        auto s=pack_strip_bfp4(w.data(),k,false);
        require(s.size()==bh_strip_bytes(fmt,k),"strip size");
        packed.insert(packed.end(),s.begin(),s.end());
    }
    return packed;
}
struct Fixture {
    std::vector<uint8_t> gu=matrix(2*H,K), dn=matrix(K,H);
    Row x{};
    std::array<float,K> ref{};
    Fixture() {
        std::array<float,2*H> gu_out{};
        std::array<uint16_t,H> h{};
        for (unsigned i=0;i<K;++i) x[i]=f32_to_bf16(coef(i+8731));
        for (unsigned i=0;i<2*H;i+=16)
            matvec_strip_proxy(gu.data()+i/16*bh_strip_bytes(fmt,K),fmt,K,x.data(),gu_out.data()+i,nullptr,true);
        for (unsigned i=0;i<2*H;++i)
            require(gu_out[i]==coef(i)*bf16_to_f32(x[col(i,K)]),"CPU gate/up KAT");
        for (unsigned i=0;i<H;++i) {
            float g=gu_out[i];
            h[i]=f32_to_bf16((g/(1.f+std::exp(-g)))*gu_out[H+i]);
        }
        for (unsigned i=0;i<K;i+=16)
            matvec_strip_proxy(dn.data()+i/16*bh_strip_bytes(fmt,H),fmt,H,h.data(),ref.data()+i,nullptr,true);
        for (unsigned i=0;i<K;++i)
            require(ref[i]==coef(i)*bf16_to_f32(h[col(i,H)]) && std::abs(ref[i])>.01f,"CPU down KAT");
    }
    double compare(const Row& y) const {
        double err=0,norm=0;
        for (unsigned i=0;i<K;++i) {
            double v=bf16_to_f32(y[i]),d=v-ref[i];
            if (!std::isfinite(v) || std::abs(d)>.04*std::abs(ref[i]))
                throw std::runtime_error("KAT lane="+std::to_string(i)+" expected="+std::to_string(ref[i])+" actual="+std::to_string(v));
            err+=d*d; norm+=double(ref[i])*ref[i];
        }
        double rel=std::sqrt(err/norm);
        require(rel<.02,"KAT relative L2="+std::to_string(rel));
        return rel;
    }
};

// CPU mock exercises the exact teardown path used on an exception during DMA.
template<class Device> double exercise(Device& d,const Fixture& f) {
    double rel;
    try {
        enter("firmware"); d.load_firmware(brisc_bh_gsq_bin,sizeof(brisc_bh_gsq_bin));
        enter("workers"); d.check_workers(); require(d.usable_tiles()==120,"expected 120 workers");
        enter("BAR4"); d.test_bar4();
        enter("pool"); auto pool=d.init_expert_pool(0,1,H,K,fmt,320ull<<20,BH_DRAM_CHANNEL_BYTES);
        require(pool.ksplit_gu && pool.slot_stride==622080 && pool.max_slots>=1,"quarter layout");
        d.write_expert_slot(pool,0,f.gu.data(),f.dn.data());
        Row y{}; BhMoeExpertEntry e{}; e.run_dn=1; e.n_tok=1; e.weight[0]=1.f;
        enter("DMA"); d.exec_moe_layer_bf16(f.x.data(),1,K,&e,1,y.data(),K,10.f);
        enter("post-workers"); d.check_workers();
        enter("answer"); rel=f.compare(y);
    } catch (...) {
        d.park(); std::fprintf(stderr,"park called after failure; not certified\n"); throw;
    }
    enter("park"); d.park(); return rel;
}
struct Mock {
    Row y{}; int parks=0,checks=0; bool timeout=false;
    void load_firmware(auto...) {}
    void check_workers() { ++checks; }
    unsigned usable_tiles() { return 120; }
    void test_bar4() {}
    ExpertPoolLayout init_expert_pool(auto...) {
        ExpertPoolLayout p{}; p.ksplit_gu=true; p.slot_stride=622080; p.max_slots=1; return p;
    }
    void write_expert_slot(auto...) {}
    void exec_moe_layer_bf16(const uint16_t*,int,int,BhMoeExpertEntry*,int,uint16_t* dst,int,float) {
        if(timeout) throw std::runtime_error("0xbad10002");
        std::copy(y.begin(),y.end(),dst);
    }
    void park() { ++parks; }
};
void cpu(const Fixture& f) {
    Mock good;
    std::transform(f.ref.begin(),f.ref.end(),good.y.begin(),f32_to_bf16);
    require(exercise(good,f)<.005 && good.parks==1 && good.checks==2,"mock");
    for (unsigned bad : {0x7f80u,0xff80u,0x7fc1u,0u,0x3f80u,0x10000u}) {
        Mock m; m.y=good.y; m.timeout=bad>65535; m.y[752]=uint16_t(bad);
        try { exercise(m,f); } catch (const std::runtime_error&) {
            require(m.parks==1 && stage==std::string(m.timeout?"DMA":"answer"),"mock failure path"); continue;
        }
        throw std::runtime_error("accepted corrupt result");
    }
    std::puts("PASS CPU quarter, all lanes, nonfinite/zero/wrong/timeout and park");
}
void locked(const char* arg,const char* path) {
    int fd=std::stoi(arg); struct stat s{},t{};
    require(fd>2 && !::fstat(fd,&s) && !::lstat(path,&t) && S_ISREG(s.st_mode) &&
            s.st_dev==t.st_dev && s.st_ino==t.st_ino && !::flock(fd,LOCK_EX|LOCK_NB),"missing supervisor lock");
}
}
int main(int argc,char** argv) try {
    if (argc==2 && std::string(argv[1])=="--cpu-test") { cpu(Fixture{}); return 0; }
    require(argc==6 && std::string(argv[1])=="--locked" && ::getuid()!=0,"use check_p150.sh");
    struct rlimit zero{}; require(!::setrlimit(RLIMIT_CORE,&zero),"core limit");
    for (int sig : {SIGINT,SIGTERM,SIGHUP}) std::signal(sig,SIG_IGN);
    locked(argv[2],LOCK21); locked(argv[3],LEGACY21);
    enter("binding"); require(p150_serial::requested().size()==1,"one serial per child");
    const auto bound=p150_serial::resolve(0);
    require(bound.path==argv[4] && bound.bdf==argv[5],"changed binding");
    enter("reference"); Fixture f;
    enter("open"); double rel;
    {
        BlackholeDevice dev(0,true);
        require(p150_serial::resolve(0)==bound,"changed binding");
        rel=exercise(dev,f);
    }
    enter("close"); require(p150_serial::resolve(0)==bound,"changed binding");
    std::printf("PASS serial=%s channels=8 words=256 lanes=5120 rel_L2=%.9g\nBH parked all opened cards\n",bound.serial.c_str(),rel);
    return 0;
} catch(const std::exception& e) { std::fprintf(stderr,"FAIL stage=%s: %s\n",stage,e.what()); return 1; }
