// No device class, CUDA library or firmware. Exercise the real peer and packetizer.
#include "peer_core.hpp"
#include "nano_plan.hpp"
#include <cassert>
#include <iostream>
#include <vector>
using namespace nano_peer;
using nano::detail::Packet;
namespace {
constexpr float poison=-100000;
struct Call {
    unsigned l,n;
    std::vector<int32_t> ids;
    std::vector<float> x,w,y;
    explicit Call(unsigned layer,unsigned rows):l(layer),n(rows),ids(n*K),x(n*Width),w(n*K),y(n*Width,poison){
        for(unsigned i=0;i<n*K;++i){
            ids[i]=(511+layer*7+(i%K)*13+(i/K)%4)%512;
            w[i]=Scale*((i%K)+1)/55;
        }
        for(unsigned i=0;i<x.size();++i)x[i]=(int(i%61)-30)*.125f;
    }
};
float value(unsigned slot,unsigned k,uint16_t x){
    return (1+slot%61)*.25f + (1+slot/61)*.125f+float(k%31)*.0625f+std::bit_cast<float>(uint32_t(x)<<16);
}
enum Fault { OK, Drop, Double, Dirty, Missing, Nan, Timeout, BadStart, BadPark, WrongSlot, Reweight };
struct Mock {
    Fault fault;
    int attempts=0,finishes=0;
    bool clean=false;
    void prepare(){ ++attempts; require(fault!=BadStart,"KAT rejected"); }
    bool finish(bool ok)noexcept{ ++finishes; clean=ok;return fault!=BadPark; }
    void execute(unsigned c,unsigned l,unsigned n,const uint16_t* x,const int32_t* ids,const float* w,float* y){
        require(c==l%2 && c<2 && fault!=Timeout,"timeout or parity");
        nano::detail::execute(c,l,n,x,ids,w,y,[&](const Packet& p,const uint16_t* a,float* b){
            for(unsigned i=0;i<p.header.num_tokens*Width;++i){
                assert(std::isnan(b[i])); b[i]=fault==Dirty?1.f:0.f;
            }
            for(unsigned i=0;i<p.header.num_experts;++i){
                auto& e=p.entries[i];
                unsigned slot=e.dram_delta_gu/Stride;
                assert(e.dram_delta_gu==e.dram_delta_dn && slot*Stride==e.dram_delta_gu);
                if(i==0 && fault==WrongSlot)++slot;
                for(unsigned j=0;j<e.n_tok;++j){
                    if(i==0 && !j && fault==Drop) continue;
                    float m=e.weight[j];
                    if(i==0 && !j && fault==Double)m*=2;
                    if(fault==Reweight)m*=m;
                    for(unsigned k=0;k<Width;++k){
                        const auto pos=e.tok_idx[j]*Width+k;
                        b[pos]+=m*value(slot,k,a[pos]);
                    }
                }
            }
        });
        if(fault==Missing)y[n*Width-1]=std::numeric_limits<float>::quiet_NaN();
        if(fault==Nan)y[1]=std::numeric_limits<float>::infinity();
    }
};
// Unpacketized, original route order, FP64 oracle. No dependency on group ordering.
bool match(const Call& a){
    for(unsigned i=0;i<a.n*Width;++i){
        double ref=0;
        for(unsigned j=i/Width*K;j<(i/Width+1)*K;++j)
            ref+=double(a.w[j])*value((a.l>>1)*512+a.ids[j],i%Width,narrow(a.x[i]));
        if(!std::isfinite(a.y[i]) || std::abs(a.y[i]-ref)>3e-5)return false;
    }
    return true;
}
bool trial(Call& a,Fault fault){
    Mock m{fault};Session<Mock> s(m);
    try {s.start(); s.forward(a.l,a.n,a.x.data(),a.ids.data(),a.w.data(),a.y.data());s.stop();}
    catch(const std::exception&){
        s.abort(); assert(m.attempts==1 && m.finishes==1 && (m.clean==(fault==BadPark)));
        if(fault!=BadPark)for(float y:a.y)assert(y==poison);
        try{s.start();assert(false);}catch(const std::exception&){} return false;
    }
    assert(m.attempts==1 && m.finishes==1 && m.clean);
    return match(a);
}
}
int main(){
    for(unsigned l=0;l<28;++l)for(unsigned n=1;n<=32;++n){Call a(l,n);assert(trial(a,OK));}
    for(auto f:{Drop,Double,Dirty,Missing,Nan,Timeout,BadStart,BadPark,WrongSlot,Reweight}){Call a(27,17);assert(!trial(a,f));}
    for(unsigned i=0;i<10;++i){
        Call a(0,32);
        switch(i){case 0:a.ids.back()=-1;break;case 1:a.ids[8]=a.ids[1];break;case 2:a.w[4]=0;break;
            case 3:a.x.back()=NAN;break;case 4:a.w.back()=INFINITY;break;case 5:a.l=28;break;
            case 6:a.n=0;break;case 7:a.n=33;break;case 8:a.x[3]=std::numeric_limits<float>::max();break;case 9:a.ids[23]=512;break;}
        assert(!trial(a,OK));
    }
    std::cout<<"PASS 896 peer mock merges across 28 ordinals, T=1..32; 20 faults rejected by guard or independent oracle\n";
}
