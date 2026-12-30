// Debug-only synchronization. The measured build takes this branch only under BH_VERIFY.
#pragma once
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>
#include "bh_peer.hpp"
namespace bhcheck {
inline bool enabled() { static const bool v=std::getenv("BH_VERIFY")!=nullptr; return v; }
constexpr int D=5120, K=6;
inline bool copy(void* to,const void* from,size_t n) {return cudaMemcpy(to,from,n,cudaMemcpyDefault)==cudaSuccess;}
inline bool verify(int layer,int t,p150::BhP150Peer* peer,const int32_t* original,const float* w,
                   const float* const* ptrs,const float* zero,const float* y,const float* shared,
                   const int32_t* map,const float* rows,const float* out,cudaStream_t st,std::string& err) {
    const bool pf=map!=nullptr;
    auto fail=[&](const char* why){err=std::string("BH merge: ")+why; return false;};
    if(cudaStreamSynchronize(st)!=cudaSuccess) return fail("stream");
    std::vector<float> weights(t*K);
    if(!copy(weights.data(),w,t*K*4)) return fail("weights");
    std::vector<int> used(t*K);
    int hits=0;
    for(int r=0;r<t*K;r++) {
        const int e=original[r];
        if(e<0 || e>=384) return fail("ID");
        const bool selected=peer->owns(layer,e);
        if(pf) {
            if(selected!=(map[r]==-1)) return fail("prefill mask");
            if(!selected && (map[r]<0 || map[r]>=t*K || used[map[r]]++)) return fail("local row");
        } else if(selected!=(ptrs[r]==zero)) return fail("decode mask");
        hits+=selected;
    }
    if(bool(hits)!=bool(y)) return fail("return presence");
    std::array<float,D> value,expect,actual;
    int checked=0;
    for(int a=0;a<t;a++) {
        if(pf && a>0 && a!=t/2 && a!=t-1 && a%2048!=2047 && a%2048!=0) continue;
        const int offset=a*D;
        expect.fill(0.f);
        if(pf && y) std::copy_n(y+offset,D,expect.data());
        for(int r=a*K;r<(a+1)*K;r++) {
            if(peer->owns(layer,original[r])) continue;
            const float* src=pf?rows+size_t(map[r])*D:ptrs[r];
            if(!copy(value.data(),src,D*4)) return fail("local copy");
            for(int i=0;i<D;i++) expect[i]=std::fma(weights[r],value[i],expect[i]);
        }
        if(!pf && y) for(int i=0;i<D;i++) expect[i]+=y[offset+i];
        if(shared) {
            if(!copy(value.data(),shared+offset,D*4)) return fail("shared copy");
            for(int i=0;i<D;i++) expect[i]+=value[i];
        }
        if(!copy(actual.data(),out+offset,D*4)) return fail("output");
        for(int i=0;i<D;i++) if(!std::isfinite(expect[i]) || std::memcmp(&expect[i],&actual[i],4)!=0) {
            std::fprintf(stderr,"BH DIFFER pf=%d L=%d T=%d a=%d i=%d host=%a gpu=%a\n",int(pf),layer,t,a,i,expect[i],actual[i]);
            return fail("not exact");
        }
        checked++;
    }
    std::fprintf(stderr,"BH EXACT pf=%d L=%d T=%d hits=%d mask=%d rows=%d\n",int(pf),layer,t,hits,t*K,checked);
    return true;
}
inline bool sample(int t,int layer,bool hit) {
    static thread_local int count[7][2]{};
    return t<=6 && (hit || layer==20) && count[t][hit]++<2;
}
}
