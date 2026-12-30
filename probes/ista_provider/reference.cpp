// CPU-only test harness. No engine factory, plugin registration, loader or I/O.
#include "../ista_override_engine/t158.hpp"
#include <openssl/sha.h>
#include <vector>
#include <cstring>
#include <stdexcept>

namespace {
using namespace t158;
constexpr int H=2304, L=D*H;
using Bytes=std::vector<unsigned char>;
void check(bool ok) { if (!ok) throw std::runtime_error("validation"); }
void append(Bytes& b,const void* src,size_t size) {
    auto p=static_cast<const unsigned char*>(src);
    b.insert(b.end(),p,p+size);
}
Digest hash(const void* data,size_t n) {
    Digest d{};
    check(SHA256(static_cast<const unsigned char*>(data),n,d.data())!=nullptr);
    return d;
}
void project(const float* x,const float* w,float* out,int k,int n) {
    // FP32 KN storage, blocks of 64, left-to-right sums within and across blocks.
    std::fill_n(out,n,0.f);
    std::array<float,D> partial;
    for(int b=0;b<k;b+=64) {
        std::fill_n(partial.data(),n,0.f);
        for(int i=b;i<b+64;++i)
            for(int j=0;j<n;++j) partial[j]+=x[i]*w[i*n+j];
        for(int j=0;j<n;++j) out[j]+=partial[j];
    }
}
bool finite(float x) { return std::isfinite(x); }
class Reference final:public Provider {
    Manifest actual{};
    std::array<std::vector<float>,9> weight;
public:
    // `context` is supplied by the trusted offline verifier (not a live Pack).
    Reference(Arm arm,const Digest& context,const int* keys,const float*const* p) {
        static_assert(sizeof(int)==4 && sizeof(float)==4);
        actual.arm=arm;
        int a=int(arm);
        check(a>=1 && a<=3);
        Bytes root;
        append(root,&a,4);
        append(root,context.data(),32);
        for(int r=0;r<3;++r) {
            Key key{keys[2*r],keys[2*r+1],{}};
            check(key.layer>=0 && key.layer<Layers && key.expert>=0 && key.expert<Experts);
            if(r) check(key.layer*Experts+key.expert>keys[2*r-2]*Experts+keys[2*r-1]);
            Bytes stream;
            append(stream,&a,4);
            append(stream,context.data(),32);
            append(stream,keys+2*r,8);
            for(int j=3*r;j<3*r+3;++j) {
                weight[j].assign(p[j],p[j]+L);
                check(std::all_of(weight[j].begin(),weight[j].end(),finite));
                Digest d=hash(weight[j].data(),L*4);
                append(stream,d.data(),32);
            }
            key.triple=hash(stream.data(),stream.size());
            actual.keys[r]=key;
            append(root,keys+2*r,8);
            append(root,key.triple.data(),32);
        }
        actual.identity=hash(root.data(),root.size());
    }
    bool attest(const Manifest& expected) const noexcept override { return actual==expected; }
    bool compute(const Request& req,std::span<const float,D> x,std::span<float,D> y,Request& receipt) const noexcept override {
        if(req.arm!=actual.arm || req.identity!=actual.identity || !req.step || req.destination<0 ||
           req.destination>=K*TMax || !std::all_of(x.begin(),x.end(),finite)) return false;
        for(int j=0;j<3;++j) if(req.key==actual.keys[j]) {
            std::array<float,H> gate,up;
            project(x.data(),weight[3*j].data(),gate.data(),D,H);
            project(x.data(),weight[3*j+1].data(),up.data(),D,H);
            for(int i=0;i<H;++i) {
                if(!finite(gate[i]) || !finite(up[i])) return false;
                float c=std::min(gate[i],10.f);
                gate[i]=(c/(1.f+std::exp(-c)))*std::clamp(up[i],-10.f,10.f);
            }
            project(gate.data(),weight[3*j+2].data(),y.data(),H,D);
            if(!std::all_of(y.begin(),y.end(),finite)) return false;
            receipt={actual.arm,actual.identity,actual.keys[j],req.step,req.destination};
            return true;
        }
        return false;
    }
};
}

// Fixed private wire record: arm, identity, 3 x (layer,expert,triple digest).
extern "C" int exercise(int arm,const unsigned char* wire,const unsigned char* context,const int* keys,
                        const float*const* p,int count,const int* which,const int* ids,const float* x,float* y) noexcept {
    try {
        Manifest m;
        Digest ctx;
        std::memcpy(ctx.data(),context,32);
        std::memcpy(&m.arm,wire,4);
        std::memcpy(m.identity.data(),wire+4,32);
        for(int r=0;r<3;++r) {
            auto base=wire+36+40*r;
            std::memcpy(&m.keys[r].layer,base,4);
            std::memcpy(&m.keys[r].expert,base+4,4);
            std::memcpy(m.keys[r].triple.data(),base+8,32);
        }
        const Reference ref(Arm(arm),ctx,keys,p);
        Boundary boundary;
        std::string error;
        if(!boundary.open(Arm(arm),{m,&ref},error)) return 0;
        for(int j=0;j<6;++j) {
            auto bad=m;
            if(j==0) bad.identity[0]^=1;
            if(j==1) bad.keys[0].triple[31]^=1;
            if(j==2) bad.keys[1].expert^=1;
            if(j==3) std::swap(bad.keys[0],bad.keys[1]);
            if(j==4) bad.arm=Arm(arm%3+1);
            if(j==5) bad.keys[2].layer^=1;
            check(!ref.attest(bad));
        }
        std::array<float,D> invalid{};
        Request req{m.arm,m.identity,m.keys[0],0,0},receipt;
        std::span<float,D> first(y,D);
        check(!ref.compute(req,invalid,first,receipt));
        req.step=1;req.destination=K*TMax;
        check(!ref.compute(req,invalid,first,receipt));
        req.destination=0;req.key.triple[0]^=1;
        check(!ref.compute(req,invalid,first,receipt));
        req.key=m.keys[0]; invalid[0]=std::numeric_limits<float>::quiet_NaN();
        check(!ref.compute(req,invalid,first,receipt));
        std::vector<float> bank(Floats);
        for(int i=0;i<count;++i) {
            int j=which[2*i],slot=which[2*i+1];
            check(j>=0 && j<3 && slot>=0 && slot<K);
            check(boundary.begin(1,error));
            for(int l=0;l<Layers;++l) {
                std::array<int,K> filler{};
                int offset=0;
                for(auto& v:filler) {
                    while(std::any_of(m.keys.begin(),m.keys.end(),[&](Key key){return key.layer==l && key.expert==offset;})) ++offset;
                    v=offset++;
                }
                bool chosen=l==keys[2*j];
                Mask mask;
                check(boundary.run(l,1,K,chosen?ids+i*K:filler.data(),x+i*D,bank.data(),mask,error));
                check(mask.bits==(chosen?uint64_t(1)<<slot:0));
                if(chosen) std::copy_n(bank.data()+D*slot,D,y+i*D);
            }
            check(boundary.finish(true,error));
        }
        return 1;
    } catch(...) { return -1; }
}
