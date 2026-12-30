#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <random>
#include <stdexcept>
#include <vector>

namespace stock {
using Words=std::vector<uint32_t>;
using Rows=std::vector<float>;
constexpr unsigned D=5120,H=2304;
inline void need(bool ok) { if(!ok) throw std::runtime_error("invalid pair"); }
enum Stage : unsigned {G,U,A,Y};
struct Owner {unsigned e; Stage s; unsigned n;};
using Wave=std::vector<Owner>;
using Plan=std::vector<Wave>;
inline unsigned nt(Stage s){return s==Y?160:72;}
inline unsigned kt(Stage s){return s==Y?72:s==A?0:160;}
inline Plan plan(bool shared){
    Plan p;
    auto stream=[&](unsigned first,unsigned count,Stage begin,Stage end){
        unsigned used=0;
        for(unsigned e=first;e<first+count;++e) for(unsigned j=begin;j<=end;++j){
            auto s=Stage(j);
            for(unsigned n=0;n<nt(s);++n){
                if(used++%110==0)p.emplace_back();
                p.back().push_back({e,s,n});
            }
        }
    };
    if(shared){stream(0,2,G,U);stream(0,2,A,A);stream(0,2,Y,Y);}
    else for(unsigned e:{0,1})for(Stage s:{G,U,A,Y})stream(e,1,s,s);
    return p;
}
inline void check(const Plan& p,bool shared){
    unsigned seen[2][4][160]={},step=0,count=0;
    need(p.size()==(shared?8:10));
    for(auto& wave:p){
        need(!wave.empty()&&wave.size()<=110); ++step;
        for(auto [e,s,n]:wave){
            need(e<2&&s<=Y&&n<nt(s)&&kt(s)==kt(wave.front().s)&&!seen[e][s][n]);
            auto ready=[&](Stage src,unsigned i){need(seen[e][src][i]&&seen[e][src][i]<step);};
            if(s==A){ready(G,n);ready(U,n);}
            if(s==Y)for(unsigned i=0;i<72;++i)ready(A,i);
            seen[e][s][n]=step; ++count;
        }
    }
    need(count==752);
}
// 2x3 distinct native synthetic [K,N] page streams. All blocks normalized.
using Weights=std::array<std::array<Words,3>,2>;
inline Weights synthetic(){
    Weights w;
    std::mt19937 gen(134);
    for(auto& bank:w)for(auto& mat:bank){
        mat.resize(11520*272);
        auto* bytes=reinterpret_cast<unsigned char*>(mat.data());
        for(unsigned p=0;p<11520;++p,bytes+=1088)for(unsigned b=0;b<64;++b){
            bytes[b]=119+gen()%4;
            for(unsigned i=0;i<16;++i){
                unsigned c=(gen()&255)|(i==0?64:0);
                bytes[64+16*b+i]=c==128?0:c;
            }
        }
    }
    return w;
}
inline uint16_t bf(float x){
    need(std::isfinite(x)); auto b=std::bit_cast<uint32_t>(x);
    auto v=uint16_t((b+32767+((b>>16)&1))>>16); need((v&0x7f80)!=0x7f80); return v;
}
inline float fp(uint16_t v){return std::bit_cast<float>(uint32_t(v)<<16);}
inline unsigned pos(unsigned t,unsigned c){return (c/16)*128+t*16+c%16;}
inline uint16_t get(const Words& a,unsigned t,unsigned c){return a[pos(t,c)/2]>>(16*(c&1));}
inline void put(Words& a,unsigned t,unsigned c,float v){
    auto& x=a[pos(t,c)/2]; unsigned shift=16*(c&1);
    x=(x&~(65535u<<shift))|(uint32_t(bf(v))<<shift);
}
// Local ID 0/1 map to the two resident weight banks; rest not owned.
struct Routes {
    std::vector<unsigned> ids;
    std::array<std::vector<unsigned>,2> slots;
    unsigned validate() const {
        need(!ids.empty()&&ids.size()<=48&&ids.size()%6==0);
        unsigned mask=0;
        for(unsigned r=0;r<ids.size();++r){
            need(ids[r]<384);
            for(unsigned j=r-r%6;j<r;++j)need(ids[j]!=ids[r]);
        }
        for(unsigned e:{0,1}){
            need(!slots[e].empty()&&slots[e].size()==size_t(std::count(ids.begin(),ids.end(),e)));
            uint64_t used=0;
            for(auto r:slots[e]){
                need(r<ids.size()&&ids[r]==e&&!(used&(1ULL<<r)));
                used|=1ULL<<r; mask|=1u<<(r/6);
            }
        }
        return mask;
    }
    Words pack(const Rows& x,int expert=-1) const {
        auto mask=validate(); need(x.size()==ids.size()/6*D&&expert>=-1&&expert<2);
        Words a(4*D);
        for(unsigned t=0;t<8;++t){
            if(expert<0&&!(mask&(1u<<t)))continue;
            if(expert>=0&&t>=slots[expert].size())break;
            unsigned src=expert<0?t:slots[expert][t]/6;
            for(unsigned c=0;c<D;++c)put(a,t,c,x[src*D+c]);
        }
        return a;
    }
    void scatter(const Words& a,const Words& b,bool shared,Rows& dst) const {
        validate();need(a.size()==4*D&&b.size()==4*D && &a!=&b&&dst.size()==ids.size()*D);
        // Validate all selected rows before either commit.
        for(bool commit:{false,true})for(unsigned e:{0,1})for(unsigned i=0;i<slots[e].size();++i){
            unsigned r=slots[e][i];
            for(unsigned c=0;c<D;++c){
                float v=fp(get(e?b:a,shared?r/6:i,c));
                if(commit)dst[r*D+c]=v;else need(std::isfinite(v));
            }
        }
    }
};
}
