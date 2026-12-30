// Private T440 peer instrumentation only. No device headers needed by CPU fixtures.
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <fcntl.h>
#include <unistd.h>

extern thread_local uint32_t seq19;
namespace diag19 {
constexpr int K=5120;
inline bool nonfinite(uint16_t y) { return (y & 0x7f80u)==0x7f80u; }
struct Stats {
    int bad=0, inactive=0;
    float max_x=0, max_bf=0;
    std::array<int,8> first{};
};
template<class S> Stats inspect(const S& s) {
    Stats r;
    for(int j=0;j<s.T*K;++j) {
        r.max_x=std::max(r.max_x,std::fabs(s.input[j]));
        const float v=std::bit_cast<float>(uint32_t(s.x[j])<<16);
        r.max_bf=std::max(r.max_bf,std::fabs(v));
        const auto y=s.y[j];
        if(nonfinite(y)) {
            if(r.bad<8) r.first[r.bad]=j;
            ++r.bad;
        } else if(!s.active[j/K] && (y & 0x7fffu)) ++r.inactive;
    }
    return r;
}
// Native little-endian T=1 record, routed IDs in dispatch order, not prompt text.
struct Capture {
    uint32_t magic=0x19313530, layer=0, seq=0, count=0;
    int32_t ids[6]={-1,-1,-1,-1,-1,-1};
    float weights[6]{};
    float input[K]{};
    uint16_t output[K]{};
};
static_assert(sizeof(Capture)==30784);
template<class S> void describe(const S& s,uint32_t seq,const Stats& a,FILE* out,Capture* cap) {
    if(cap) {cap->layer=s.layer;cap->seq=seq;}
    std::fprintf(out,"BH19 layer=%d card=%d seq=%u T=%d pf=%d max_x=%.9g max_bf=%.9g nonfinite=%d inactive_nonzero=%d bad8=",s.layer,s.layer%2,seq,s.T,int(s.pf),a.max_x,a.max_bf,a.bad,a.inactive);
    for(int k=0;k<std::min(a.bad,8);++k) {
        int j=a.first[k];std::fprintf(out,"(%d,%d,0x%04x)",j/K,j%K,unsigned(s.y[j]));
    }
    std::fprintf(out,"\n");
    for(int t=0;t<s.T;++t) {
        if(s.T>6 && !a.bad && !a.inactive) break;
        std::fprintf(out,"BH19 t=%d active=%d expert_ids=[",t,int(s.active[t]));
        for(int r=0;r<s.width;++r) for(auto p:s.groups[r]) if(p.t==t) {
            const int id=s.ids[s.layer*s.width+r];
            std::fprintf(out," %d",id);
            if(cap && cap->count<6) {cap->ids[cap->count]=id;cap->weights[cap->count++]=p.w;}
        }
        std::fprintf(out," ] weights=[");
        for(int r=0;r<s.width;++r) for(auto p:s.groups[r]) if(p.t==t) std::fprintf(out," %a",double(p.w));
        std::fprintf(out," ]\n");
    }
    std::fflush(out);
    if(cap) {std::copy_n(s.input.data(),K,cap->input);std::copy_n(s.y.data(),K,cap->output);}
}
inline bool save(const Capture& c) {
    char path[512];std::snprintf(path,sizeof(path),"%s/bad-%d-%u-%u.bin",DIR19,int(getpid()),c.layer,c.seq);
    const int fd=::open(path,O_CREAT|O_EXCL|O_CLOEXEC|O_WRONLY|O_NOFOLLOW,0600);
    if(fd<0) return false;
    auto n=::write(fd,&c,sizeof(c));return ::close(fd)==0 && n==ssize_t(sizeof(c));
}
}
