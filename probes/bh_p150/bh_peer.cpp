// SPDX-License-Identifier: Apache-2.0
#include "bh_peer.hpp"
#include "quarter.hpp"
#include "brisc_bh_gsq.inc"
#include <array>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <exception>
#include <fcntl.h>
#include <mutex>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

namespace p150 {
namespace {
using namespace bh_gsq;
using Clock=std::chrono::steady_clock;
constexpr int K=5120, F=2304, R=6, Q=4, L=40;
constexpr size_t GU=2*F/16*bh_strip_bytes(BH_FMT_BFP4,K), DN=K/16*bh_strip_bytes(BH_FMT_BFP4,F);
static_assert(GU+DN==19906560);
constexpr uint64_t scratch=256ull<<20, scratch_bytes=32ull<<20, base=320ull<<20;
void require(bool ok,const char* message) { if(!ok) throw std::runtime_error(message); }
struct Input {
    int fd;
    Input(const std::string& path, size_t bytes) : fd(open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK)) {
        struct stat st{};
        if(fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_uid!=geteuid() || (st.st_mode&0077) || st.st_nlink!=1 || st.st_size!=off_t(bytes)) {
            if(fd>=0) ::close(fd);
            throw std::runtime_error("invalid private bank file");
        }
        posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL);
    }
    ~Input() { ::close(fd); }
    void take(void* ptr,size_t n) {
        auto* dst=static_cast<char*>(ptr);
        while(n) {
            auto got=read(fd,dst,n);
            if(got<0 && errno==EINTR) continue;
            require(got>0,"short bank read");
            n-=got; dst+=got;
        }
    }
};
struct Card {
    BlackholeDevice d;
    ExpertPoolLayout pool;
    Card(int id,int width,bool dma) : d(id,dma) {
        d.load_firmware(brisc_bh_gsq_bin,sizeof(brisc_bh_gsq_bin));
        d.check_workers();
        require(d.usable_tiles()==120,"need 120 workers");
        pool=d.init_expert_pool(0,1,F/Q,K,BH_FMT_BFP4,base,BH_DRAM_CHANNEL_BYTES);
        const auto slots=uint32_t(20*Q*width);
        require(pool.ksplit_gu && pool.pool_base==base && pool.slot_stride==622080 && pool.max_slots>=slots &&
                base+uint64_t(slots)*pool.slot_stride<=BH_DRAM_CHANNEL_BYTES,"bad resident geometry");
        std::fprintf(stderr,"BH card=%d quarter_stride=%u slots=%u capacity=%u end_per_ch=%llu\n",id,pool.slot_stride,slots,pool.max_slots,(unsigned long long)(base+uint64_t(slots)*pool.slot_stride));
    }
};
struct Pair { uint16_t t; float w; };
}

struct BhP150Peer::State {
    int width;
    std::array<std::array<int,384>,L> slots;
    std::vector<int32_t> ids;
    std::unique_ptr<Card> cards[2];
    std::thread worker;
    std::mutex m;
    std::condition_variable cv;
    enum Phase { idle,run,done,stop } phase=idle;
    std::exception_ptr failure;
    int layer=0,T=0;
    bool pf=false;
    std::vector<float> input;
    std::vector<uint16_t> x,y,token;
    std::vector<float> weight;
    std::vector<std::vector<Pair>> groups;
    std::vector<BhMoeExpertEntry> dec;
    std::vector<BhPrefillMoeEntry> pre;
    std::vector<unsigned char> active;
    struct Counts { long long calls=0,pairs=0,us=0,wait=0; } counts[2][2];

    State(const std::string& dir,int n,Mode mode) : width(n) {
        require(width==2 || width==75,"unsupported bank width");
        auto t0=Clock::now();
        ids.resize(width*L); groups.resize(width);
        Input index(dir+"/ids.bin",ids.size()*4), bank(dir+"/bank.bin",ids.size()*(GU+DN));
        index.take(ids.data(),ids.size()*4);
        for(int l=0;l<L;l++) {
            slots[l].fill(-1);
            for(int r=0;r<width;r++) {
                int e=ids[l*width+r];
                require(e>=0 && e<384 && slots[l][e]<0,"invalid bank ID");
                slots[l][e]=r;
            }
        }
        std::vector<uint8_t> gu(GU),dn(DN);
        for(int c=0;c<2;c++) {
            if((!c && (mode==Mode::bar1 || mode==Mode::dma1)) || (c && mode==Mode::dma0)) {
                if(lseek(bank.fd,off_t(20*width)*(GU+DN),SEEK_CUR)<0) throw std::runtime_error("bank seek");
                continue;
            }
            cards[c]=std::make_unique<Card>(c,width,!c || (mode!=Mode::bar1 && mode!=Mode::mixed));
            auto& card=*cards[c];
            for(int i=0;i<20*width;i++) {
                bank.take(gu.data(),GU); bank.take(dn.data(),DN);
                write_quarters(card.d,card.pool,i,gu,dn);
                if((i+1)%width==0) {
                    off_t span=off_t(width)*(GU+DN);
                    posix_fadvise(bank.fd,(20*c+i/width)*span,span,POSIX_FADV_DONTNEED);
                }
            }
            card.d.check_workers();
        }
        std::fprintf(stderr,"BH loaded width=%d bytes=%zu seconds=%.3f\n",width,size_t(bool(cards[0])+bool(cards[1]))*width*20*(GU+DN),std::chrono::duration<double>(Clock::now()-t0).count());
        worker=std::thread([this]{ loop(); });
    }
    void loop() {
        std::unique_lock lock(m);
        for(;;) {
            cv.wait(lock,[&]{return phase==run || phase==stop;});
            if(phase==stop) return;
            lock.unlock();
            auto t0=Clock::now();
            try { execute(); } catch(...) { failure=std::current_exception(); }
            counts[layer/20][pf].us+=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-t0).count();
            lock.lock(); phase=done; cv.notify_one();
        }
    }
    void execute() {
        auto& card=*cards[layer/20];
        x.resize(T*K); y.resize(T*K);
        for(int i=0;i<T*K;i++) {
            x[i]=f32_to_bf16(input[i]);
            require((x[i]&0x7f80)!=0x7f80,"invalid activation");
        }
        pre.clear(); dec.clear(); token.clear(); weight.clear();
        size_t pairs=0;
        for(int r=0;r<width;r++) if(!groups[r].empty()) {
            const auto& g=groups[r];
            pairs+=g.size();
            for(int q=0;q<Q;q++) {
                const uint32_t delta=(((layer%20)*width+r)*Q+q)*card.pool.slot_stride;
                if(pf) {
                    BhPrefillMoeEntry a{}; a.run_dn=1; a.dram_delta_gu=a.dram_delta_dn=delta;
                    a.pair_offset=token.size(); a.n_tok=g.size();
                    for(auto p:g) { token.push_back(p.t); weight.push_back(p.w); }
                    pre.push_back(a);
                } else {
                    BhMoeExpertEntry a{}; a.run_dn=1; a.dram_delta_gu=a.dram_delta_dn=delta;
                    a.n_tok=g.size();
                    for(size_t i=0;i<g.size();i++) { a.tok_idx[i]=g[i].t; a.weight[i]=g[i].w; }
                    dec.push_back(a);
                }
            }
        }
        if(pf) {
            require(pre.size()<=BH_PF_MOE_MAX_EXPERTS && token.size()==Q*pairs,"prefill geometry");
            card.d.exec_prefill_moe_layer_bf16(scratch,scratch_bytes,x.data(),T,K,pre.data(),pre.size(),token.data(),weight.data(),token.size(),y.data(),K,10.f);
        } else {
            require(dec.size()<=BH_MOE_MAX_EXPERTS,"decode geometry");
            card.d.exec_moe_layer_bf16(x.data(),T,K,dec.data(),dec.size(),y.data(),K,10.f);
        }
        auto& stat=counts[layer/20][pf]; stat.pairs+=pairs; stat.calls++;
    }
    void shutdown() {
        if(!worker.joinable()) return;
        std::unique_lock lock(m);
        cv.wait(lock,[&]{return phase!=run;});
        phase=stop; lock.unlock(); cv.notify_one(); worker.join();
        for(int c=1;c>=0;c--) if(cards[c]) {
            for(int f=0;f<2;f++) {
                auto a=counts[c][f];
                std::fprintf(stderr,"BH card=%d prefill=%d calls=%lld pairs=%lld worker_us=%lld join_us=%lld\n",c,f,a.calls,a.pairs,a.us,a.wait);
            }
            cards[c]->d.check_workers(); cards[c]->d.park(); cards[c].reset();
        }
        if(failure) std::rethrow_exception(failure);
        std::fprintf(stderr,"BH parked all opened cards\n");
    }
    ~State() { try { shutdown(); } catch(...) { std::fprintf(stderr,"BH shutdown failure\n"); } }
};

BhP150Peer::BhP150Peer(const std::string& dir,int width,Mode mode) : s(std::make_unique<State>(dir,width,mode)) {}
BhP150Peer::~BhP150Peer()=default;
void BhP150Peer::close() { s->shutdown(); }
int BhP150Peer::expert(int l,int r) const {
    require(l>=0 && l<L && r>=0 && r<s->width,"bank index");
    return s->ids[l*s->width+r];
}
bool BhP150Peer::owns(int l,int e) const noexcept {
    return l>=0 && l<L && e>=0 && e<384 && s->cards[l/20] && s->slots[l][e]>=0;
}
int BhP150Peer::start(int l,int t,const float* x,const int32_t* ids,const float* w,bool pf) {
    std::lock_guard lock(s->m);
    require(s->phase==State::idle && l>=0 && l<L && t>0 && t<=(pf?2048:6) && x && ids && w,"invalid BH submit");
    s->active.assign(t,0);
    for(auto& g:s->groups) g.clear();
    int hits=0,unique=0;
    for(int i=0;i<t*R;i++) {
        int e=ids[i]; if(e==-1) continue;
        require(owns(l,e) && std::isfinite(w[i]) && w[i]>0,"bad BH route");
        auto& g=s->groups[s->slots[l][e]];
        require(g.empty() || g.back().t!=i/R,"duplicate BH route");
        if(g.empty()) unique++;
        g.push_back({uint16_t(i/R),w[i]}); s->active[i/R]=1; hits++;
    }
    if(!hits) return 0;
    // A disjoint T6 window could have 36 distinct experts, i.e. 144
    // quarters. Use the shared prefill format if decode cannot represent it.
    s->pf=pf || unique*Q>int(BH_MOE_MAX_EXPERTS);
    s->layer=l; s->T=t; s->input.assign(x,x+t*K);
    s->phase=State::run; s->cv.notify_one();
    return hits;
}
void BhP150Peer::finish(float* dst) {
    auto t0=Clock::now();
    std::unique_lock lock(s->m);
    require(dst && (s->phase==State::run || s->phase==State::done),"bad BH join");
    s->cv.wait(lock,[&]{return s->phase==State::done;});
    if(s->failure) std::rethrow_exception(s->failure);
    for(int t=0;t<s->T;t++) for(int i=t*K;i<(t+1)*K;i++) {
        float v=bf16_to_f32(s->y[i]);
        require(std::isfinite(v) && (s->active[t] || v==0),"bad BH output");
        dst[i]=v;
    }
    s->counts[s->layer/20][s->pf].wait+=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-t0).count();
    s->phase=State::idle;
}
}
