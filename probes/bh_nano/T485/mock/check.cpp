#include "nano_bridge.hpp"
#include <string>
using namespace basalt::models::mistral5::nano_bridge;
static int starts, stops, calls, next_row, ordinal, total;
static std::string mode;
constexpr float scale = 3.16f;
static float in[96*latent], out[96*latent], w[96*routes];
static int32_t e[96*routes];
int nano_start() { ++starts; return mode == "start" ? -1 : 0; }
int nano_stop() { ++stops; return mode == "stop" ? -1 : 0; }
int nano_forward(unsigned l,unsigned n,const float* x,const int32_t* id,const float* rw,float* y) {
    ++calls;
    assert(pending.empty() && l == unsigned(ordinal) && l < 28 && n == unsigned(std::min(32,total-next_row)));
    if (mode=="peer") return -1;
    for (unsigned r=0;r<n;++r,++next_row) {
        for (int j=0;j<10;++j) {
            assert(id[10*r+j] == e[10*next_row+j]);
            assert(rw[10*r+j] == w[10*next_row+j]);
        }
        for (int j=0;j<latent;++j) {
            assert(x[latent*r+j] == in[latent*next_row+j]);
            y[latent*r+j] = x[latent*r+j]+l;
        }
    }
    if (mode=="output") y[0]=NAN;
    return 0;
}
int main(int argc,char** argv) {
    mode=argc>1 ? argv[1] : "ok";
    struct stat st{};
    st.st_mode = S_IFREG;
    st.st_size = 59214119810LL;
    constexpr auto stamp = 1798603127429653888LL;
    st.st_mtim.tv_sec = stamp / 1000000000;
    st.st_mtim.tv_nsec = stamp % 1000000000;
    assert(matches_manifest(st));
    ++st.st_size; assert(!matches_manifest(st)); --st.st_size;
    ++st.st_mtim.tv_nsec; assert(!matches_manifest(st));
    assert(!supported(0,4) && !supported(9,0) && !supported(1,1) && !supported(1,3));
    int owner=1, other=2;
    assert(peer.start(&owner) == (mode!="start"));
    assert(!peer.start(&other) && starts==1);
    peer.stop(&other);
    if (mode=="start") { peer.stop(&owner); assert(stops==0); return 0; }
    if (mode=="stop") { peer.stop(&owner); return 2; }
    for (int i=0;i<96*latent;++i) in[i] = i;
    for (int i=0;i<96*routes;++i) { e[i]=i%512; w[i]=(1+i%10)*scale/55.f; }
    auto run=[&] { peer.run(&owner,ordinal,total,scale,in,e,w,out,17); };
    if (mode=="ok") {
        for (ordinal=0;ordinal<28;++ordinal) for (total=1;total<=96;++total) {
            next_row=0; run();
            assert(next_row==total && pending.empty() && syncs==2*calls && copies==4*calls);
            for (int i=0;i<total*latent;++i) assert(out[i]==in[i]+ordinal);
        }
        struct Moe { int layer; };
        struct Mtp { Moe moe{28}; } drafter;
        for (int spec : {0,4}) for (int slots : {1,2,4,8}) {
            assert(supported(slots,spec));
            const Mtp* mt = spec ? &drafter : nullptr;
            assert(is_drafter(mt,drafter.moe)==(spec==4));
            total = slots * (spec ? spec : 1);
            for (ordinal=0;ordinal<28;++ordinal) {
                Moe decoder{ordinal};
                assert(!is_drafter(mt, decoder));
                next_row=0; run();
                assert(next_row==total && pending.empty() && syncs==2*calls && copies==4*calls);
                for (int i=0;i<total*latent;++i) assert(out[i]==in[i]+ordinal);
            }
            std::printf("CPU mock: spec=%d slots=%d T=%d PASS\n",spec,slots,total);
        }
        peer.stop(&owner); peer.stop(&owner);
        assert(!peer.start(&owner));
        assert(stops==1);
        std::printf("CPU mock: 28 ordinals x 1..96 rows; %d calls, %d stream fences\n", calls,syncs);
        return 0;
    }
    total=32;
    if (mode=="capture") capturing=true;
    if (mode=="launch") launch_error=true;
    if (mode=="sync_in") fail_sync=1;
    if (mode=="sync_out") fail_sync=2;
    if (mode=="copy_in") fail_copy=2;
    if (mode=="copy_out") fail_copy=4;
    if (mode=="mtp") ordinal=28;
    if (mode=="bad_id") e[1]=512;
    if (mode=="bad_sum") w[319]+=0.00032f;
    if (mode=="nan") w[11]=NAN;
    for (int i=0;i<2;++i) {
        try {run(); assert(false);} catch(const std::runtime_error&) {}
        assert(calls == int(mode=="sync_out" || mode=="copy_out" || mode=="peer" || mode=="output"));
    }
    peer.stop(&owner); // poisoned: must fail with status 1
    return 2;
}
