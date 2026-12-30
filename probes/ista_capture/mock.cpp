// Host-only exercise of the exact scoped producer and pointer selection.
#include "ista_capture.hpp"
#include <array>
#include <string_view>
using namespace ista_capture;
struct Slot { int windows; };
struct Win { bool reading; struct { int n_tokens; bool row_tokens; } d; };
struct Geo {
    int n_layers=40,n_used=K,n_expert=384,n_embd=N,n_ff_exp=2304;
    float weight_scale=1.5f,clamp_exp[40]{};
};
struct Layer {
    int gu_type=19,d_type=19,blob_bytes=6912000;
    bool has_per_expert() const { return false; }
};
int main(int argc,char** argv) {
    if (argc!=2) return 2;
    const std::string_view mode(argv[1]);
    if (!start()) return 3;
    if (!s.data) return mode=="disabled" ? 0 : 4;
    Geo g;
    Layer el;
    std::array<Slot,1> slots{};
    if (mode=="format") el.d_type=16;
    int32_t ids[K]={383,4,27,6,311,0};
    if (mode=="duplicate") ids[1]=ids[0];
    float w[K]={.125f,.25f,.0625f,.375f,.1875f,.5f};
    float x[N],dev[N*K],host[N*K],alias[N*K];
    const float* ptr[K];
    int calls=0;
    for (int i=-1;i<=windows;++i) {
        const int width=i%8+1;
        slots[0].windows=i+(mode=="gap");
        Window scope(slots,Win{i==-1,{width,width>1}});
        if (!s.active) continue;
        const int mask = i%3==0 ? 0 : i%3==1 ? 63 : 37;
        for (int l=0;l<40;++l) {
            if (mode=="missing" && l==2) continue;
            g.clamp_exp[l]=10.f;
            const int tag=1000000*i+20000*l;
            for (int j=0;j<N;++j) x[j]=float(tag+j);
            for (int k=0;k<K;++k) {
                ptr[k]=((mask>>k)&1 ? dev : alias)+k*N;
                for (int j=0;j<N;++j) {
                    dev[k*N+j]=float(tag+j+10000*k+1);
                    host[k*N+j]=-dev[k*N+j];
                }
            }
            if (mode=="pointer") ptr[0]=alias+N;
            const auto transfer=[&](Record& r,const float* weights,const float* gpu){
                ++calls;
                std::memcpy(r.weights,weights,sizeof r.weights);
                for (int k=0;k<K;++k) if (r.gpu_mask & (1u<<k)) std::memcpy(r.y[k],gpu+k*N,sizeof r.y[k]);
                return mode!="copy";
            };
            if (!visit(l,width,mode!="peer",g,el,ids,x,w,ptr,dev,alias,host,transfer)) { s.bad=true; break; }
        }
    }
    const bool ok=stop(mode!="unclean");
    return ok && calls==count ? 0 : 5;
}
