// CPU-only byte and ownership oracle. No TT libraries, inputs or kernel builds.
#include "../pair_stock/pair.hpp"
#include "pages.hpp"
#include <cstring>
#include <iostream>

using namespace stock;
static_assert(std::endian::native==std::endian::little && sizeof(float)==4);
using Pair=std::array<Words,2>;
struct Output {
    unsigned bank,mask,epoch;
    Words data;
};
using Returns=std::array<Output,2>;

// Expert IDs 0 and 1 are resident labels as in T134. Slot position is never
// inferred from the resident label or from order within the CSR.
static Routes route(unsigned T,unsigned a,unsigned b){
    Routes r;
    for(unsigned t=0;t<T;++t){
        unsigned ka=(a+3*t+b)%6, kb=(ka+1+(b+t)%5)%6;
        for(unsigned k=0;k<6;++k){
            unsigned e=(k==ka && (a>>t&1))?0:(k==kb && (b>>t&1))?1:383-6*t-k;
            if(e<2) r.slots[e].push_back(6*t+k);
            r.ids.push_back(e);
        }
    }
    for(auto& csr:r.slots)std::reverse(csr.begin(),csr.end());
    return r;
}
static unsigned mask_of(const Routes& r,unsigned bank){
    unsigned m=0;
    for(auto slot:r.slots[bank])m|=1u<<(slot/6);
    return m;
}
static unsigned count(unsigned mask){
    need(mask>0 && mask<256);
    return std::popcount(mask);
}
static void bounds(unsigned n,unsigned mask,unsigned src,unsigned scratch,unsigned base,unsigned page,unsigned len){
    need(n<160 && src%16==0 && scratch%16==0 && base%64==0 && page==64 && len==10240*count(mask));
    need(src<=UINT32_MAX-511 && scratch<=UINT32_MAX-511 && base<=UINT32_MAX-(len-1));
    need(src+511<scratch || scratch+511<src);
}
// Independent host inverse: popcount of lower token bits, not CSR index.
static void scatter(const Routes& r,const Returns& y,unsigned epoch,Rows& dst){
    r.validate(); need(epoch && dst.size()==r.ids.size()*D);
    for(unsigned e:{0,1}){
        const auto& z=y[e];
        need(z.bank==e && z.epoch==epoch && z.mask==mask_of(r,e));
        need(z.data.size()==2560*count(z.mask));
        for(auto w:z.data)need((w&0x7f80u)!=0x7f80u && (w&0x7f800000u)!=0x7f800000u);
    }
    // Nothing in the caller's six-slot buffer changes before BOTH checks pass.
    for(unsigned e:{0,1})for(auto slot:r.slots[e]){
        unsigned t=slot/6;
        unsigned j=std::popcount(y[e].mask&((1u<<t)-1));
        for(unsigned c=0;c<D;++c){
            uint32_t w=y[e].data[(j*D+c)/2];
            uint32_t bits=(w>>(16*(c&1)))<<16;
            dst[slot*D+c]=std::bit_cast<float>(bits);
        }
    }
}
static unsigned rejected=0, comparisons=0;
template<class F> static void reject(F f){
    try{f();}catch(const std::runtime_error&){++rejected;return;}
    throw std::logic_error("accepted corruption");
}
static void compare(const Plan& plan,const Pair& tags,const Routes& r,bool faults=false){
    r.validate();
    Pair full=tags;
    Returns packed{};
    std::array<std::vector<unsigned>,2> seen;
    for(unsigned e:{0,1}){
        unsigned mask=mask_of(r,e), pages=160*count(mask);
        packed[e]={e,mask,93,Words(pages*16,0x7fc07fc0)};
        seen[e].resize(pages);
        for(unsigned t=0;t<8;++t)if(!(mask>>t&1))
            for(unsigned c=0;c<D;c+=2)full[e][pos(t,c)/2]=0x7fc07fc0;
    }
    // Simulate deferred NoC reads of scratch, not immediate consumption.
    unsigned owners=0;
    for(auto& wave:plan)for(auto [e,s,n]:wave)if(s==Y){
        ++owners;
        auto& z=packed[e];
        bounds(n,z.mask,0x1010,0x1210,0x100000+e*0x20000,64,z.data.size()*4);
        alignas(64) unsigned scratch[128];
        std::array<std::pair<unsigned,unsigned>,8> issued{};
        unsigned jobs=0;
        compact::writer(full[e].data()+128*n,scratch,z.mask,n,[&](unsigned page,unsigned off){
            need(jobs<8 && page==160*jobs+n && off==64*jobs && page<seen[e].size());
            need(!seen[e][page]++);
            issued[jobs++]={page,off};
        });
        need(jobs==count(z.mask));
        for(unsigned j=0;j<jobs;++j){
            auto [page,off]=issued[j];
            std::memcpy(z.data.data()+16*page,scratch+off/4,64);
        }
    }
    need(owners==320);
    for(auto& pages:seen)need(std::all_of(pages.begin(),pages.end(),[](unsigned v){return v==1;}));
    Rows dst(r.ids.size()*D,-777.75f), expected=dst;
    r.scatter(full[0],full[1],true,expected);
    scatter(r,packed,93,dst);
    need(std::memcmp(dst.data(),expected.data(),dst.size()*sizeof(float))==0);
    ++comparisons;
    if(!faults)return;
    auto invalid=[&](auto change){
        auto y=packed; auto q=r;
        Rows before(dst.size(),-3.25f), after=before;
        change(q,y);
        reject([&]{scatter(q,y,93,after);}); need(after==before);
    };
    invalid([](auto&,auto& y){std::swap(y[0],y[1]);});
    invalid([](auto&,auto& y){y[1].epoch--;});
    invalid([](auto&,auto& y){y[0].mask^=3;});
    invalid([](auto&,auto& y){y[1].data.pop_back();});
    invalid([](auto&,auto& y){y[0].data.push_back(0);});
    invalid([](auto&,auto& y){y[1].data.back()=0x7f800000;});
    invalid([](auto&,auto& y){y[1].data.back()=0x7fc0;});
    invalid([](auto& q,auto&){q.ids[0]=384;});
    invalid([](auto& q,auto&){q.ids[0]=q.ids[1];});
    invalid([](auto& q,auto&){q.slots[0].pop_back();});
    invalid([](auto& q,auto&){q.slots[1][1]=q.slots[1][0];});
    invalid([](auto& q,auto&){q.slots[0][0]=q.slots[1][0];});
    invalid([](auto& q,auto&){q.slots[0][0]=48;});
    invalid([](auto& q,auto&){q.ids.pop_back();});
    // A permutation of finite data is not self-identifying: parity oracle detects it.
    std::swap_ranges(packed[0].data.begin(),packed[0].data.begin()+16,packed[0].data.begin()+16);
    scatter(r,packed,93,dst);
    need(std::memcmp(dst.data(),expected.data(),dst.size()*sizeof(float))!=0);
}
int main(){
    auto p=plan(true);check(p,true);
    Pair tags{Words(4*D),Words(4*D)};
    std::mt19937 gen(219);
    for(auto& bank:tags)for(auto& word:bank){
        // Mix distinct signs, signed zeros, subnormal and normal finite bit patterns.
        word=gen()&0xfefffeff;
    }
    tags[0][0]=0x80000000; tags[1][0]=0x80010001;
    unsigned masks=0;
    for(unsigned T=1;T<=8;++T)for(unsigned a=1;a<(1u<<T);++a)for(unsigned b=1;b<(1u<<T);++b){
        auto r=route(T,a,b);
        need(r.validate()==(a|b) && mask_of(r,0)==a && mask_of(r,1)==b);
        ++masks;
        // Every nonempty mask in each bank at every T, plus directed overlaps.
        if(b==a || b==((1u<<T)-1-a))compare(p,tags,r);
    }
    need(masks==86368);
    compare(p,tags,route(8,0x85,0x92),true);
    compare(p,tags,route(8,0x21,0x4a));
    compare(p,tags,route(8,0x80,0x01));
    for(unsigned i=0;i<64;++i)compare(p,tags,route(8,gen()%255+1,gen()%255+1));
    for(unsigned m:{0,256})reject([&]{count(m);});
    for(auto x:std::vector<std::array<unsigned,6>>{{160,0,512,64,64,10240},{0,4,512,64,64,10240},
        {0,0,528,32,64,10240},{0,0,512,64,512,10240},{0,0,512,64,64,10239},
        {0,0,256,64,64,10240},{0,0,516,64,64,10240},{0,0,512,0xffffffc0,64,10240}})
        reject([&]{bounds(x[0],1,x[1],x[2],x[3],x[4],x[5]);});
    std::cout<<"PASS: "<<masks<<" ordered mask pairs; "<<comparisons<<" full scatters; "
             <<rejected<<" invalid cases rejected; finite page swap detected by parity only\n";
}
