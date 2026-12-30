#include "pair.hpp"
#include <cstring>
#include <iostream>

using namespace stock;
using Stages=std::array<std::array<Words,4>,2>;
static unsigned rejected=0;
template<class F> void reject(F f){
    try{ f(); }catch(const std::runtime_error&){++rejected;return;}
    throw std::logic_error("accepted negative");
}

// Decode one BFP8_B [K,32] column strip, accumulate in increasing K.
static void project(const Words& x,const Words& w,Words& y,Stage s,unsigned n){
    float sums[8][32]={};
    for(unsigned k=0;k<kt(s);++k){
        auto tile=reinterpret_cast<const unsigned char*>(&w[272*(k*nt(s)+n)]);
        for(unsigned i=0;i<32;++i){
            float row[32];
            for(unsigned half=0;half<2;++half){
                unsigned block=(i/16*2+half)*16+i%16;
                float scale=std::ldexp(1.f,int(tile[block])-133);
                for(unsigned j=0;j<16;++j){
                    int b=tile[64+block*16+j];
                    row[16*half+j]=(b>=128?-(b&127):b)*scale;
                }
            }
            for(unsigned t=0;t<8;++t){
                float a=fp(get(x,t,32*k+i));
                for(unsigned j=0;j<32;++j)sums[t][j]+=a*row[j];
            }
        }
    }
    for(unsigned t=0;t<8;++t)for(unsigned j=0;j<32;++j)put(y,t,32*n+j,sums[t][j]);
}

static Stages run(const Weights& w,const Rows& x,const Routes& routes,bool shared){
    auto p=plan(shared);check(p,shared);
    auto a=routes.pack(x,shared?-1:0),b=shared?Words{}:routes.pack(x,1);
    Stages y;
    for(auto& bank:y)for(Stage s:{G,U,A,Y})bank[s].resize(nt(s)*128,0x7fc07fc0);
    for(auto& wave:p)for(auto [e,s,n]:wave){
        auto& bank=y[e];
        if(s!=A){
            const auto& input=s==Y?bank[A]:(shared||!e?a:b);
            project(input,w[e][s==Y?2:unsigned(s)],bank[s],s,n);
        }else for(unsigned t=0;t<8;++t)for(unsigned j=32*n;j<32*n+32;++j){
            float g=std::min(10.f,fp(get(bank[G],t,j)));
            float u=std::clamp(fp(get(bank[U],t,j)),-10.f,10.f);
            put(bank[A],t,j,g/(1.f+std::exp(-g))*u);
        }
    }
    for(unsigned e:{0,1})for(Stage s:{G,U,A,Y}){
        unsigned active=shared?routes.validate():(1u<<routes.slots[e].size())-1;
        for(unsigned t=0;t<8;++t)for(unsigned c=0;c<nt(s)*32;++c){
            float v=fp(get(y[e][s],t,c));need(std::isfinite(v));
            if(!(active&(1u<<t)))need(v==0);
        }
    }
    return y;
}

static Routes make(unsigned T,unsigned ma,unsigned mb){
    Routes r;
    for(unsigned t=0;t<T;++t)for(unsigned k=0;k<6;++k){
        unsigned e=2+k;
        if((ma>>t&1)&&k==5-t%6)e=0;
        if((mb>>t&1)&&k==(8-t)%6)e=1;
        if(e<2)r.slots[e].push_back(6*t+k);
        r.ids.push_back(e);
    }
    for(auto& slots:r.slots)std::reverse(slots.begin(),slots.end());
    return r;
}
static bool same(const Rows& a,const Rows& b){return a.size()==b.size()&&!std::memcmp(a.data(),b.data(),a.size()*4);}
static void parity(const Weights& w,unsigned T,unsigned ma,unsigned mb){
    auto r=make(T,ma,mb);need(r.validate()==(ma|mb));
    Rows x(T*D);std::mt19937 rng(134);
    for(auto& v:x)v=(int(rng()%4001)-2000)/777.f;
    auto packed=r.pack(x);
    for(unsigned i=0;i<8*D;++i){
        unsigned t=i/16%8,c=i/128*16+i%16;
        uint16_t actual=packed[i/2]>>(16*(i%2));
        need(actual==((ma|mb)>>t&1?bf(x[t*D+c]):0));
    }
    auto serial=run(w,x,r,false),pair=run(w,x,r,true);
    for(unsigned e:{0,1})for(Stage s:{G,U,A,Y})for(unsigned i=0;i<r.slots[e].size();++i)
        for(unsigned c=0;c<nt(s)*32;++c)
            need(get(serial[e][s],i,c)==get(pair[e][s],r.slots[e][i]/6,c));
    Rows ref(T*6*D),dst;
    for(unsigned i=0;i<ref.size();++i)ref[i]=float(i%337)/337;
    dst=ref; auto orig=ref;
    r.scatter(serial[0][Y],serial[1][Y],false,ref);
    auto& a=pair[0][Y];auto& b=pair[1][Y];
    r.scatter(a,b,true,dst);need(same(dst,ref));
    for(unsigned i=0;i<dst.size();++i){
        unsigned slot=i/D,e=r.ids[slot];
        need(dst[i]==(e<2?fp(get(pair[e][Y],slot/6,i%D)):orig[i]));
    }
    for(unsigned t=0;t<8;++t)for(unsigned j=0;j<8;++j){
        if(!(ma>>t&1))a[t*8+j]=0x7fc07fc0;
        if(!(mb>>t&1))b[t*8+j]=0x7fc07fc0;
    }
    dst=orig;r.scatter(a,b,true,dst);need(same(dst,ref));
    reject([&]{r.scatter(a,a,true,dst);});
    reject([&]{r.scatter(b,a,true,dst);need(same(dst,ref));});
    dst=orig;b[(r.slots[1].back()/6)*8]=0x7fc07fc0;
    reject([&]{r.scatter(a,b,true,dst);});need(same(dst,orig));
    unsigned rows=r.slots[0].size()+r.slots[1].size(),u=std::popcount(ma|mb);
    std::cout<<"T="<<T<<" union="<<u<<" selected="<<rows<<" exact stage+scatter; compact payload serial/pair="
             <<20480*rows<<"/"<<10240*(rows+u)<<" B\n";
}
int main(){
    static_assert(std::endian::native==std::endian::little);
    auto p=plan(true);check(p,true);check(plan(false),false);
    for(unsigned i=0;i<5;++i){
        auto q=p;
        if(i==0)q[6][50].n=50; // BD must restart at zero
        if(i==1)std::swap(q[4],q[6]);
        if(i==2)q[1][0].e=1;
        if(i==3)q[2].pop_back();
        if(i==4)q[3].push_back(q[4][0]);
        reject([&]{check(q,true);});
    }
    for(unsigned i=0;i<7;++i){
        auto r=make(8,0x81,0x90);
        if(i==0)r.slots[0].clear();
        if(i==1)r.slots[1].pop_back();
        if(i==2)r.slots[0][0]=r.slots[0][1];
        if(i==3)r.slots[0][0]=r.slots[1][0];
        if(i==4)r.slots[0][0]=48;
        if(i==5)r.ids[0]=384;
        if(i==6)r.ids[0]=r.ids[5];
        reject([&]{r.validate();});
    }
    unsigned count=0;
    for(unsigned t=1;t<=8;++t)for(unsigned a=1;a<(1u<<t);++a)for(unsigned b=1;b<(1u<<t);++b){
        need(make(t,a,b).validate()==(a|b));++count;
    }
    auto w=synthetic();
    parity(w,1,1,1);parity(w,8,255,255);parity(w,8,0x81,0x90);parity(w,7,0x05,0x42);
    std::cout<<count<<" mask pairs validated, "<<rejected<<" negative tests passed\n";
}
