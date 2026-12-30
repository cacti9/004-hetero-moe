// SPDX-License-Identifier: Apache-2.0
#include "bh_peer.hpp"
#include "bh_gsq_quant.h"
#include <algorithm>
#include <cmath>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <random>
#include <stdexcept>
#include <vector>

namespace {
using namespace bh_gsq;
constexpr int K=5120,F=2304,T=6,R=6;
constexpr size_t g=bh_strip_bytes(BH_FMT_BFP4,K),d=bh_strip_bytes(BH_FMT_BFP4,F);
std::vector<float> proxy(std::ifstream& bank,int index,const float* x) {
    std::vector<uint8_t> packed(19906560);
    bank.seekg(int64_t(index)*packed.size());
    if(!bank.read((char*)packed.data(),packed.size())) throw std::runtime_error("test bank");
    std::vector<uint16_t> xb(K),h(F);
    for(int i=0;i<K;i++) xb[i]=f32_to_bf16(x[i]);
    std::vector<float> gu(2*F),y(K);
    for(int i=0;i<2*F;i+=16) matvec_strip_proxy(packed.data()+i/16*g,BH_FMT_BFP4,K,xb.data(),gu.data()+i,nullptr,true);
    for(int i=0;i<F;i++) {
        float gate=std::min(gu[i],10.f), up=std::clamp(gu[i+F],-10.f,10.f);
        h[i]=f32_to_bf16(gate/(1.f+std::exp(-gate))*up);
    }
    for(int i=0;i<K;i+=16) matvec_strip_proxy(packed.data()+2*F/16*g+i/16*d,BH_FMT_BFP4,F,h.data(),y.data()+i,nullptr,true);
    return y;
}
}
void peer_test() {
    const char* root=std::getenv("BH_BANK");
    if(!root || !std::getenv("BH_DIAG")) throw std::runtime_error("test launcher");
    std::string step=std::getenv("BH_DIAG");
    using Mode=p150::BhP150Peer::Mode;
    const int n=step.starts_with("full") ? 75 : 2;
    const bool solo=step=="bar1" || step=="dma1";
    Mode mode=step=="bar1" ? Mode::bar1 : step=="dma1" ? Mode::dma1 :
              step.ends_with("dma0") ? Mode::dma0 : step.ends_with("dual") ? Mode::dual : throw std::runtime_error("bad diagnostic");
    std::ifstream bank(std::string(root)+"/bank.bin",std::ios::binary);
    p150::BhP150Peer peer(root,n,mode);
    std::mt19937 rng(374);
    std::vector<float> x(T*K);
    for(auto& v:x) v=float(int(rng()%4096)-2048)/2048;
    for(int l=solo?20:0;l<(solo?21:mode==Mode::dma0?20:40);l++) {
        std::vector<int32_t> ids(T*R,-1);
        std::vector<float> w(T*R,0.f),out(T*K),ref(T*K);
        if(peer.start(l,T,x.data(),ids.data(),w.data(),false)) throw std::runtime_error("empty dispatch");
        for(int t=0;t<T;t++) for(int r=0;r<2;r++) if((t+1)&(1<<r)) {
            int i=t*R+(t+3*r)%R; ids[i]=peer.expert(l,r*(n-1)); w[i]=0.13f*(t+1+r);
        }
        if(peer.start(l,T,x.data(),ids.data(),w.data(),false)!=6) throw std::runtime_error("pair count");
        peer.finish(out.data());
        // Independent full-width CPU reference at both layer boundaries on both cards.
        bool cpu=l==0 || l==19 || l==20 || l==39;
        double err=0,norm=0;
        for(int t=0;t<T;t++) for(int r=0;r<2;r++) if((t+1)&(1<<r)) {
            int i=t*R+(t+3*r)%R;
            std::vector<float> single(K);
            if(cpu) single=proxy(bank,n*l+r*(n-1),x.data()+t*K);
            else {
                int32_t id[R]={ids[i],-1,-1,-1,-1,-1}; float wt[R]={1.f};
                if(peer.start(l,1,x.data()+t*K,id,wt,false)!=1) throw std::runtime_error("singleton");
                peer.finish(single.data());
            }
            for(int j=0;j<K;j++) ref[t*K+j]+=w[i]*single[j];
        }
        auto check=[&](const std::vector<float>& y) {
            double worst=0;
            for(size_t t=0;t<y.size()/K;t++) {
                err=norm=0;
                for(int j=0;j<K;j++) {
                    double v=ref[(t%T)*K+j],diff=y[t*K+j]-v;
                    err+=diff*diff; norm+=v*v;
                }
                if(t%T==3 ? err!=0 : !(norm>0 && err/norm<0.05*0.05)) {
                    std::fprintf(stderr,"merge mismatch layer=%d t=%zu rel_L2=%g expected:actual",l,t,std::sqrt(err/norm));
                    for(int j=0,k=0;j<K && k<4;j++) if(ref[(t%T)*K+j]!=y[t*K+j]) {
                        std::fprintf(stderr," [%d]=%g:%g",j,ref[(t%T)*K+j],y[t*K+j]); k++;
                    }
                    std::fprintf(stderr,"\n"); throw std::runtime_error("merge mismatch");
                }
                if(norm) worst=std::max(worst,std::sqrt(err/norm));
            }
            return worst;
        };
        double rd=check(out);
        if(solo) {
            std::printf("layer=%d ref=cpu decode_max=%.6g\n",l,rd);
            if(mode==Mode::bar1) for(int count=1;count<=T;count++) {
                std::vector<double> times;
                std::vector<float> y(count*K);
                for(int i=0;i<11;i++) {
                    auto a=std::chrono::steady_clock::now();
                    peer.start(l,count,x.data(),ids.data(),w.data(),false); peer.finish(y.data());
                    times.push_back(std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-a).count());
                    check(y);
                }
                std::sort(times.begin(),times.end()); std::printf("MMIO T=%d median_us=%.2f\n",count,times[5]);
            }
            continue;
        }
        constexpr int P=512;
        std::vector<float> px(P*K),pw(P*R),py(P*K);
        std::vector<int32_t> pi(P*R);
        for(int t=0;t<P;t++) {
            std::copy_n(x.data()+t%T*K,K,px.data()+t*K);
            std::copy_n(ids.data()+t%T*R,R,pi.data()+t*R);
            std::copy_n(w.data()+t%T*R,R,pw.data()+t*R);
        }
        if(peer.start(l,P,px.data(),pi.data(),pw.data(),true)!=P) throw std::runtime_error("prefill count");
        peer.finish(py.data());
        std::printf("layer=%d ref=%s decode_max=%.6g prefill_max=%.6g\n",l,cpu?"cpu":"single",rd,check(py));
    }
    peer.close();
}
