#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>

// Main decoder only. The separate MTP expert ordinal is not a bank member.
namespace nano_peer {
inline void require(bool b,const char *why) { if(!b) throw std::runtime_error(why); }
constexpr unsigned Width=768, K=10, Max=32, Layers=28, Experts=512;
constexpr float Scale=3.16f;
constexpr uint64_t Base=512ull<<20, Stride=442368, Channels=8, Slots=7168;
static_assert(Base+Stride*Slots < (4080ull<<20) && Slots*2==Layers*Experts);
static_assert(Channels*Stride==2*Width*4096*9/16);
inline uint16_t narrow(float x) {
    auto u=std::bit_cast<uint32_t>(x);
    require((u&0x7fffffffu)<0x7f800000u,"nonfinite input");
    auto v=uint16_t((u+0x7fffu+((u>>16)&1u))>>16);
    require((v&0x7fffu)<0x7f80u,"bf16 overflow");
    return v;
}
// A call owns ALL routes. No local reduction, residual or shared-expert add here.
// The driver returns the final weighted latent. Never add to prior output memory.
template<class Driver> class Session {
    enum State { cold, loading, running, failed, closed } state=cold;
    Driver& dev;
    std::array<uint16_t,Max*Width> in;
    std::array<float,Max*Width> out;
public:
    explicit Session(Driver& d): dev(d) {}
    Session(const Session&)=delete;
    ~Session() { if(state==running || state==loading) abort(); }
    void abort() noexcept {
        if(state==loading || state==running) dev.finish(false);
        state=failed;
    }
    void start() {
        require(state==cold,"reused peer session"); state=loading;
        dev.prepare(); state=running;
    }
    void stop() {
        require(state==running,"no clean session to park"); state=failed;
        require(dev.finish(true),"uncertified shutdown"); state=closed;
    }
    void forward(unsigned l,unsigned n,const float* x,const int32_t* e,const float* w,float* y) {
        require(state==running && l<Layers && n && n<=Max && x && e && w && y,"invalid layer/rows/state/buffers");
        for(unsigned r=0;r<n;++r) {
            double sum=0;
            for(unsigned j=r*K;j<(r+1)*K;++j) {
                require(unsigned(e[j])<Experts && std::isfinite(w[j]) && w[j]>=0,"bad route");
                for(unsigned p=r*K;p<j;++p) require(e[p]!=e[j],"duplicate expert");
                sum+=w[j];
            }
            require(std::abs(sum-Scale)<=Scale*1e-4,"incomplete route or incorrect scale");
        }
        for(unsigned i=0;i<n*Width;++i) in[i]=narrow(x[i]);
        std::fill_n(out.data(),n*Width,std::numeric_limits<float>::quiet_NaN());
        dev.execute(l&1,l,n,in.data(),e,w,out.data());
        for(unsigned i=0;i<n*Width;++i) require(std::isfinite(out[i]),"nonfinite or missing peer lane");
        std::copy_n(out.data(),n*Width,y);
    }
};
}
