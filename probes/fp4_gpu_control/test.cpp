#include "fixture.hpp"
#include <cstdio>
using namespace fixture;
int main() {
    auto x=inputs(), q=x;
    quantize(q.data(),q.size());
    require(x==q,"input Q8");
    Address ptr{};
    for(int id=0;id<=MX;++id) {
        ptr[id]=256ull*(id+1);
        auto b=weights(id);
        require(weights(id)==b,"nondeterminism");
        int clamps=0;
        auto y=oracle(b,id,x,clamps);
        require(clamps>0 && clamps<M*F,"no clamp coverage");
        for(int r=0;r<M;++r) {
            require(relative(&y[r*H],&y[r*H])==0,"self");
            require(relative(&y[r*H],&y[((r+1)%M)*H])>.1,"duplicate token");
        }
        std::printf("id=%d type=%d bytes=%zu clamps=%d first=%.9g\n",id,type(id),b.size(),clamps,y.front());
    }
    for(int m:{1,2,4,8}) for(Arm a:{ONE_IQ,ONE_MX,ALL_IQ,SPLIT_IQ,MIXED}) {
        int seen[G*M]={};
        for(const auto& p:plans(a,m,ptr)) if(p.ng) {
            const auto s=&p.w[2*p.ng];
            const auto dst=s+p.ng+2;
            require(p.ne==m*p.ng && int(s[p.ng+1])==p.ng,"plan count");
            for(int g=0;g<p.ng;++g) {
                unsigned long long addr=0;
                std::memcpy(&addr,&p.w[2*g],8);
                require(s[g]==unsigned(g*m) && s[g+1]==unsigned((g+1)*m),"bounds");
                for(unsigned j=s[g];j<s[g+1];++j) {
                    int k=dst[j];
                    require(k>=0 && k<groups(a)*m && !seen[k]++,"destination");
                    int id=expert(a,k%groups(a));
                    require(addr==ptr[id] && p.t==type(id) && int(dst[j+p.ne])==k/groups(a),"token/role");
                }
            }
        }
        for(int k=0;k<groups(a)*m;++k) require(seen[k]==1,"missing");
    }
    std::puts("CPU fixture and 20 plan checks PASS");
}
