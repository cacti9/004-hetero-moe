// Single offline synthetic test TU. No engine factory. Keep T163's Reference
// implementation unchanged, including its private anonymous namespace.
#include "../ista_provider/reference.cpp"
#include "../ista_override_serial/serial.hpp"
#include "fixture.hpp"
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <memory>
#include <cstdio>

namespace {
using t166::Mode;
using Image=std::array<unsigned char,59>;
using Seal=std::array<unsigned char,588>;
constexpr Digest trusted={0xc5,0x3c,0x9e,0xda,0xae,0xe1,0x45,0xd6,0xca,0x70,0xe4,0x87,0x69,0xd5,0xee,0x65,
                          0xb4,0x03,0x24,0x87,0xc2,0xfa,0x75,0x18,0x12,0x5f,0x0a,0x95,0x34,0x67,0x34,0xd9};
static_assert(std::endian::native==std::endian::little);
constexpr int seals=F_SEAL_SEAL|F_SEAL_WRITE|F_SEAL_GROW|F_SEAL_SHRINK;
struct Fd {
    int value;
    explicit Fd(int v):value(v){check(v>=0);}
    Fd(const Fd&)=delete;
    Fd& operator=(const Fd&)=delete;
    ~Fd(){if(value>=0) close(value);}
};
struct Fixture:Fd {
    explicit Fixture(const Image& bytes,bool freeze=true):Fd(memfd_create("sim",MFD_CLOEXEC|MFD_ALLOW_SEALING)) {
        check(write(value,bytes.data(),bytes.size())==ssize_t(bytes.size()));
        if(freeze) check(fcntl(value,F_ADD_SEALS,seals)==0);
    }
};
Image verify_opened(int borrowed,int owned,const Digest& expected) {
    struct stat a{},b{};
    check(!fstat(borrowed,&a) && !fstat(owned,&b) && S_ISREG(b.st_mode));
    check(a.st_dev==b.st_dev && a.st_ino==b.st_ino && b.st_size==59);
    const int actual=fcntl(owned,F_GET_SEALS);
    check(actual>=0 && (actual&seals)==seals);
    Image bytes;
    check(pread(owned,bytes.data(),bytes.size(),0)==ssize_t(bytes.size()));
    check(hash(bytes.data(),bytes.size())==expected);
    return bytes;
}
template<class T> T read(const unsigned char* p) {
    T v;
    std::memcpy(&v,p,sizeof v);
    return v;
}
struct Plan {
    Digest pack,context;
    t166::Selection selection;
    std::array<Manifest,3> bundles;
    explicit Plan(const Seal& encoded) {
        check(hash(encoded.data(),encoded.size())==trusted);
        auto p=encoded.data();
        pack=read<Digest>(p); context=read<Digest>(p+32);
        for(int i=0;i<3;++i) selection.keys[i]={read<int>(p+64+i*8),read<int>(p+68+i*8)};
        selection.identity=read<Digest>(p+88);
        for(int i=0;i<3;++i) {
            auto r=p+120+i*156;
            auto& m=bundles[i];
            m.arm=read<Arm>(r); m.identity=read<Digest>(r+4);
            check(int(m.arm)==i+1);
            for(int k=0;k<3;++k) {
                auto t=r+36+40*k;
                m.keys[k]={read<int>(t),read<int>(t+4),read<Digest>(t+8)};
                check(std::pair{m.keys[k].layer,m.keys[k].expert}==selection.keys[k]);
            }
        }
    }
};

// A session owns both the sealed open file description and the immutable
// reference. No Binding, Run or provider pointer escapes. run dies first.
template<Mode Built> class Stage {
    static_assert(int(Built)>=1 && int(Built)<=5);
    static constexpr bool stock=Built==Mode::StepStock;
    static constexpr bool shadow=Built==Mode::ShadowI;
    static constexpr int arm=shadow?1:int(Built);
    const Plan plan;
    const Fd fd;
    std::unique_ptr<const Reference> ref;
    std::vector<float> bank,alias,main;
    t166::Run run;
public:
    Stage(const Stage&)=delete;
    Stage& operator=(const Stage&)=delete;
    Stage(Mode requested,const Seal& encoded,int borrowed,const t166::Selection& expected,
          bool inject_bad_weight=false):plan(encoded),fd(fcntl(borrowed,F_DUPFD_CLOEXEC,3)) {
        check(run.claim() && requested==Built);
        check(expected.keys==plan.selection.keys && expected.identity==plan.selection.identity);
        const Image image=verify_opened(borrowed,fd.value,plan.pack);
        std::array<int,6> keys;
        for(int i=0;i<6;++i) keys[i]=read<int>(image.data()+8+i*4);
        for(int i=0;i<3;++i) check(std::pair{keys[2*i],keys[2*i+1]}==plan.selection.keys[i]);
        std::string err;
        if constexpr(stock) {
            check(!inject_bad_weight && run.open(Built,plan.selection,{},err));
        } else {
            std::array<std::vector<float>,9> temp;
            std::array<const float*,9> src;
            for(int i=0;i<9;++i) {
                temp[i].resize(L);
                temp[i][0]=float(image[32+9*(arm-1)+i])/16.f;
                src[i]=temp[i].data();
            }
            if(inject_bad_weight) temp[8][L-1]=1.f;
            ref=std::make_unique<const Reference>(Arm(arm),plan.context,keys.data(),src.data());
            for(auto& v:temp) {v[0]=NAN;std::vector<float>().swap(v);}
            check(run.open(Built,{},{plan.bundles[arm-1],ref.get()},err));
        }
        check(run.keys().keys==plan.selection.keys);
        bank.resize(2*Floats);alias.resize(2*Floats);main.resize(Floats);
        check(run.attach(bank.data(),alias.data(),bank.size(),err));
    }
    void exercise_rows() {
        check(run.ready() && bool(ref)==!stock);
        check(verify_opened(fd.value,fd.value,plan.pack)==sim);
        std::string err;
        for(int step=0;step<2;++step) {
            check(run.begin(step,1,step==0,err));
            std::array<float,D> x{}; x[0]=step?16.f:-1.f;
            for(int layer=0;layer<Layers;++layer) {
                int key=-1;
                for(int i=0;i<3;++i) if(plan.selection.keys[i].first==layer) key=i;
                std::array<int32_t,K> ids{0,1,2,3,4,5};
                if(key>=0) ids[5]=plan.selection.keys[key].second;
                float* out=bank.data()+Floats+5*D;
                std::fill_n(out,D,-42.f);
                check(run.prepare(layer,1,K,ids.data(),x.data(),bank.data(),alias.data(),err));
                std::array<const float*,K> p;
                for(int j=0;j<K;++j) p[j]=(step?main:alias).data()+D*j;
                auto orig=p;
                check(run.choose(p.data(),K,main.data(),err));
                for(int j=0;j<K;++j) {
                    bool apply=key>=0 && j==5 && !stock && !shadow;
                    check(p[j]==(apply?alias.data()+Floats+5*D:orig[j]));
                }
                if(key>=0 && !stock) {
                    int first=(arm-1)*9+3*key+1;
                    double g=std::min(10.,x[0]*first/16.);
                    double u=std::clamp(x[0]*(first+1)/16.,-10.,10.);
                    double want=g/(1+std::exp(-g))*u*(first+2)/16.;
                    check(std::abs(out[0]-want)<2e-5);
                    check(std::all_of(out+1,out+D,[](float f){return f==0.f;}));
                } else check(std::all_of(out,out+D,[](float f){return f==-42.f;}));
            }
            check(run.finish(true,err));
            int matched=0,applied=0;
            for(auto& l:run.last()->layer) {
                matched+=std::popcount(l.matched()); applied+=std::popcount(l.applied);
            }
            check(matched==3 && applied==((stock||shadow)?0:3));
        }
        check(run.finalize(true) && run.finished() && !run.ready());
    }
};

template<class F> void reject(F test) {
    try {test();} catch(const std::runtime_error&) {return;}
    check(false);
}
template<Mode m> void positive() {
    auto owned=[] {
        Fixture opened(sim);
        Seal borrowed=wire;
        auto plan=Plan(wire);
        auto stage=std::make_unique<Stage<m>>(m,borrowed,opened.value,plan.selection);
        borrowed.fill(0); plan.selection={};
        return stage;
    }();
    owned->exercise_rows();
}
}
int main() {
    Fixture pack(sim), other(sim), unfrozen(sim,false);
    const auto plan=Plan(wire);
    using Test=Stage<Mode::I>;
    for(size_t i=0;i<wire.size();++i) {
        auto corrupt=wire;corrupt[i]^=1;
        reject([&]{Plan bad(corrupt);});
    }
    reject([&]{verify_opened(pack.value,other.value,plan.pack);});
    reject([&]{Test s(Mode::I,wire,unfrozen.value,plan.selection);});
    reject([&]{Test s(Mode::I,wire,-1,plan.selection);});
    auto altered=sim; altered.back()^=1;
    check(std::equal(sim.begin(),sim.begin()+32,altered.begin()));
    Fixture stale(altered);
    reject([&]{Test s(Mode::I,wire,stale.value,plan.selection);});
    reject([&]{Stage<Mode::StepStock> s(Mode::StepStock,wire,stale.value,plan.selection);});
    for(int i: {0,2,3,4,5,6}) reject([&]{Test s(Mode(i),wire,pack.value,plan.selection);});
    auto selection=plan.selection;
    selection.keys[0].second++;
    reject([&]{Test s(Mode::I,wire,pack.value,selection);});
    selection=plan.selection; selection.identity[31]^=1;
    reject([&]{Stage<Mode::StepStock> s(Mode::StepStock,wire,pack.value,selection);});
    reject([&]{Test s(Mode::I,wire,pack.value,plan.selection,true);});
    positive<Mode::I>();positive<Mode::F>();positive<Mode::MSE>();
    positive<Mode::StepStock>();positive<Mode::ShadowI>();
    puts("PASS: synthetic T163/T166; 5 modes x 2 steps x 3 matches; 588 manifest bit faults; descriptor, mode, selection, bundle and lifetime checks");
}
