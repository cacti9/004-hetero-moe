#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <vector>
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"

namespace fixture {
static_assert(std::endian::native == std::endian::little && sizeof(_Float16)==2);
constexpr int H=5120, F=2304, G=4, M=8, MX=4, copies=24;
constexpr float limit=10;
using Bytes=std::vector<uint8_t>;
using Rows=std::vector<float>;
inline void require(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
constexpr int type(int id) { return id==MX ? 39 : 19; }
constexpr size_t plane(int t) { return t==39 ? 6266880 : 2304000; }
constexpr size_t bytes(int t) { return plane(t)*3; }
struct RNG {
    uint32_t x;
    uint32_t next() { x^=x<<13; x^=x>>17; x^=x<<5; return x; }
};
inline Bytes weights(int id) {
    RNG rng{15401u+uint32_t(id)};
    const int t=type(id);
    Bytes b(bytes(t));
    for(size_t pos=0;pos<b.size();pos+=(t==39?17:50)) {
        auto p=b.data()+pos;
        if(t==39) {
            p[0]=119+rng.next()%4;
            for(int j=1;j<=16;++j) p[j]=rng.next(); // j-1 low, j+15 high
        } else {
            const _Float16 d=static_cast<_Float16>((3+rng.next()%5)/1024.f);
            std::memcpy(p,&d,2);
            for(int j=2;j<50;++j) p[j]=rng.next(); // all 11-bit grid IDs and metadata valid
        }
    }
    return b;
}
inline Rows inputs() {
    RNG rng{154001};
    Rows x(M*H);
    for(int i=0;i<M*H;++i) x[i]=(i%32==0 ? ((i/32)%2 ? 127 : -127) : int(rng.next()%255)-127)
                               *(i/H%2 ? 1.f/32 : 1.f/64);
    return x; // each block exactly representable by Q8_1
}
inline void quantize(float* x,int n) {
    for(int b=0;b<n;b+=32) {
        float peak=0;
        for(int j=0;j<32;++j) peak=std::max(peak,std::abs(x[b+j]));
        const float d=peak/127.f, rounded=float((_Float16)d);
        for(int j=0;j<32;++j) x[b+j]=d==0 ? 0 : rounded*std::clamp(std::round(x[b+j]/d),-127.f,127.f);
    }
}
// Independent scalar decoder. IQ1_S CPU table is signed, not GPU grid+1.
inline void decode(const uint8_t* p,int t,float* w) {
    if(t==39) {
        require(p[0]>=119 && p[0]<=122,"MX scale");
        const float d=std::ldexp(1.f,int(p[0])-128);
        for(int j=0;j<32;++j) w[j]=d*kvalues_fp4[(p[1+j%16]>>(4*(j/16)))&15];
    } else {
        _Float16 d;
        std::memcpy(&d,p,2);
        require(float(d)>0 && std::isfinite(float(d)),"IQ scale");
        for(int j=0;j<8;++j) {
            const int hi=p[34+2*j]+256*p[35+2*j];
            const float scale=float(d)*(2*((hi>>12)&7)+1), delta=(hi&32768)?-.125f:.125f;
            for(int r=0;r<4;++r) {
                uint64_t grid=iq1s_grid[p[2+j*4+r]+256*((hi>>(3*r))&7)];
                for(int z=0;z<8;++z) w[32*j+8*r+z]=scale*(int8_t(grid>>(8*z))+delta);
            }
        }
    }
}
inline Rows project(const uint8_t* p,int t,int n,int k,const Rows& x) {
    Rows out(n*M), row(k);
    for(int i=0;i<n;++i) {
        for(int j=0;j<k;j+=t==39?32:256) {
            decode(p,t,row.data()+j);
            p+=t==39?17:50;
        }
        for(int m=0;m<M;++m) {
            double sum=0;
            for(int j=0;j<k;++j) sum+=double(row[j])*x[m*k+j];
            out[m*n+i]=float(sum);
        }
    }
    return out;
}
inline Rows oracle(const Bytes& b,int id,const Rows& x,int& clamps) {
    const int t=type(id);
    require(b.size()==bytes(t) && x.size()==M*H,"oracle shape");
    auto g=project(b.data(),t,F,H,x), u=project(b.data()+plane(t),t,F,H,x);
    clamps=0;
    for(int i=0;i<M*F;++i) {
        clamps+=g[i]>limit || std::abs(u[i])>limit;
        float v=std::min(limit,g[i]);
        g[i]=(v/(1+std::exp(-v)))*std::clamp(u[i],-limit,limit);
    }
    quantize(g.data(),M*F);
    return project(b.data()+2*plane(t),t,H,F,g);
}
enum Arm { ONE_IQ, ONE_MX, ALL_IQ, SPLIT_IQ, MIXED, COUNT };
inline int groups(Arm a) { return a<=ONE_MX ? 1 : G; }
inline int expert(Arm a,int g) {
    if(a==ONE_IQ) return G-1;
    return a==ONE_MX || (a==MIXED && g==G-1) ? MX : g;
}
struct Plan {
    int ng=0,ne=0,t=0;
    std::array<uint32_t,3*G+2+2*G*M> w{};
    int size() const { return 3*ng+2+2*ne; }
};
using Address=std::array<unsigned long long,5>;
inline auto plans(Arm a,int m,const Address& addr) {
    require(m==1 || m==2 || m==4 || m==8,"M");
    std::array<Plan,2> result{};
    const bool split=a==SPLIT_IQ || a==MIXED;
    for(int i=0;i<=int(split);++i) {
        auto& p=result[i];
        const int base=i?G-1:0;
        const int n=p.ng=split?(i?1:G-1):groups(a);
        p.ne=n*m;
        p.t=type(expert(a,base));
        auto* start=p.w.data()+2*n;
        auto* dst=start+n+2;
        for(int g=0;g<n;++g) {
            const int id=expert(a,base+g);
            require(type(id)==p.t && addr[id] && !(addr[id]%256),"layout/address");
            std::memcpy(&p.w[2*g],&addr[id],8);
            start[g]=g*m;
            for(int r=0;r<m;++r) {
                dst[g*m+r]=r*groups(a)+base+g;
                dst[p.ne+g*m+r]=r;
            }
        }
        start[n]=p.ne; start[n+1]=n;
    }
    return result;
}
inline double relative(const float* y,const float* ref) {
    double err=0, norm=0;
    for(int j=0;j<H;++j) {
        double d=double(y[j])-ref[j]; err+=d*d; norm+=double(ref[j])*ref[j];
    }
    require(norm>0 && std::isfinite(norm+err),"missing/nonfinite/zero output");
    return std::sqrt(err/norm);
}
} // fixture
