// Synthetic CLI only. No engine, accelerator, files or real binding entry point.
#include "serial.hpp"
#include <algorithm>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>
namespace {
using namespace t166;
using namespace std::literals;
constexpr Selection keys{{9},{{{0,100},{0,101},{39,102}}}};
constexpr const char* modes[]={"invalid","I","F","MSE","step-stock","shadow-I"};
void check(bool ok) { if(!ok) throw std::runtime_error("rejected"); }

// Observe actual successful compute calls, not a mode-derived expected count.
// Provisional until prepare validates the receipt AND every output element.
struct Toy final: Provider {
    Manifest m{};
    int seq=0, layer=0, width=0;
    mutable uint64_t returned=0;
    bool corrupt=false;
    bool attest(const Manifest& b) const noexcept override { return b==m; }
    bool compute(const Request& q,std::span<const float,D> x,std::span<float,D> y,Request& got) const noexcept override {
        if(q.step!=uint64_t(seq) || q.key.layer!=layer || q.destination<0 || q.destination>=width*K ||
           q.arm!=m.arm || q.identity!=m.identity || x[0]!=1+q.destination/K) return false;
        const auto bit=1ULL<<q.destination;
        if(returned&bit) return false;
        std::fill(y.begin(),y.end(),x[0]+int(q.arm));
        got=q;
        if(corrupt) got.destination++;
        returned|=bit;
        return true;
    }
};
struct Visit {
    int id[K*TMax]{};
    const char* owner[K*TMax]{};
    const float* rp[K*TMax]{};
    std::string normalized[K*TMax];
    uint64_t main=0, computed=0, applied=0;
    bool joined=false, launched=false;
};
struct Producer {
    Toy provider;
    Run run;
    std::string error, fault;
    std::vector<float> h=std::vector<float>(2*Floats), alias=h, gpu=h, x=h;
    int pos=0, seq=0, completed=0;
    bool pending=false;
    bool drain(bool fail) {
        if(!pending || fail) return false;
        pending=false;
        ++completed;
        return true;
    }
    Producer(Mode mode,std::string inject):fault(inject) {
        check(run.claim());
        Binding b;
        if(mode!=Mode::StepStock) {
            auto& m=provider.m;
            m.arm=mode==Mode::ShadowI?Arm::I:Arm(int(mode)); m.identity=keys.identity;
            for(int i=0;i<3;i++) m.keys[i]={keys.keys[i].first,keys.keys[i].second,{uint8_t(i+1)}};
            b={m,&provider};
        }
        check(run.open(mode,keys,b,error) && run.attach(h.data(),alias.data(),h.size(),error));
        for(int t=0;t<TMax;t++) x[t*D]=t+1;
    }
    void route(Visit& v,int l,int width) {
        check(!pending);
        const int n=width*K;
        for(int r=0;r<n;r++) {
            int e=r%K;
            if(l==0 && r%K==5) e=100;
            if(l==0 && seq%2 && r==2) e=101;
            if(l==39 && r==n-K) e=102;
            v.id[r]=e;
            // Only the synthetic lookup knows which mapped rows came from file.
            v.owner[r]=e==101?"cpu":e==102?"reading":"main";
            const bool main=v.owner[r]=="main"sv;
            if(main) v.main|=1ULL<<r;
            v.rp[r]=(main?gpu.data():alias.data())+r*D;
        }
        provider.seq=seq; provider.layer=l; provider.width=width; provider.returned=0;
        provider.corrupt=fault=="provider" && seq==2;
        check(run.prepare(l,width,K,v.id,x.data(),h.data(),alias.data(),error));
        v.computed=provider.returned;
        check(run.choose(v.rp,n,gpu.data(),error));
        const bool inject=seq==2 && l==39;
        if(inject && fault=="pointer") v.rp[0]=v.rp[1];
        bool deferred=false,cpu=false,reading=false,consumed=false,advanced=false;
        int drains=0;
        auto fill=[&](std::string_view owner) {
            for(int r=0;r<n;r++) if(v.owner[r]==owner) {
                auto* dst=owner=="main"?gpu.data():h.data();
                dst[r*D]=v.id[r]+1;
            }
        };
        fill("main");
        const bool ok=serial(
            [&]{return deferred=!(inject && fault=="deferred");},
            [&]{fill("cpu"); cpu=!(inject && fault=="join");},
            [&]{fill("reading"); return reading=!(inject && fault=="reader");},
            [&]{
                switch(++drains) {
                case 1: return v.joined=deferred && cpu && reading;
                case 2: return v.launched && consumed && drain(inject && fault=="sum");
                default: return advanced && drains==3;
                }
            },
            [&]{
                if(!v.joined || (inject && fault=="launch")) return;
                std::copy_n(h.begin(),n*D,alias.begin());
                std::copy_n(h.begin()+Floats,n*D,alias.begin()+Floats);
                // Classify the exact pointers at the mock consumer, after choose.
                for(int r=0;r<n;r++) {
                    auto p=v.rp[r];
                    const bool ref=p==alias.data()+Floats+r*D;
                    if(ref) v.applied|=1ULL<<r;
                    else if(p!=gpu.data()+r*D && p!=alias.data()+r*D) return;
                    v.normalized[r]=(ref?"ref:":p==gpu.data()+r*D?"device:":"host:")+std::to_string(r);
                }
                pending=v.launched=true;
                for(int r=0;r<n;r++) {
                    const float expected=(v.applied>>r)&1 ? 1+r/K+int(provider.m.arm) : v.id[r]+1;
                    if(*v.rp[r]!=expected) return;
                }
                consumed=true;
            },
            [&]{advanced=true;});
        if(!ok) { run.finish(false,error); check(!run.last()); check(false); }
        check(drains==3 && advanced);
    }
    void step(std::string_view phase,std::span<const int> input,int pick=-1) {
        const bool prefix=phase=="prefix";
        int width=int(input.size());
        ++seq;
        check(run.begin(pos,width,prefix,error) && !run.last());
        std::array<Visit,Layers> visits{};
        for(int l=0;l<Layers;l++) route(visits[l],l,width);
        // All 40 layer drains are necessary but not sufficient. Model an
        // additional dependent operation (tail/head) after the last layer.
        check(!pending && completed==seq*(Layers+1)-1);
        pending=true;
        const bool synced=drain(seq==2 && fault=="sync");
        check(run.finish(synced,error));
        // Observe last exactly once here, never from the outer prefill loop.
        const auto* step=run.last();
        check(step && step->pos==pos && step->width==width && step->prompt==prefix);
        std::ostringstream frame;
        frame<<"S "<<seq<<' '<<phase<<' '<<pos<<' '<<pick<<' '<<synced;
        for(int token:input) frame<<' '<<token;
        frame<<'\n';
        for(int l=0;l<Layers;l++) {
            const auto& v=visits[l]; const auto& layer=step->layer[l];
            check(layer.main==v.main && layer.applied==v.applied);
            frame<<"L "<<seq<<' '<<l<<' '<<layer.matched()<<' '<<v.computed<<' '<<v.applied<<' '<<v.joined<<' '<<v.launched;
            for(int r=0;r<width*K;r++) frame<<' '<<v.id[r]<<'/'<<v.owner[r]<<'/'<<v.normalized[r];
            frame<<'\n';
        }
        std::cerr<<frame.str();
        pos+=width;
        if(pick>=0) std::cout<<"T "<<pick<<std::endl;
    }
};
} // namespace
int main(int argc,char** argv) try {
    check(argc==5);
    int mode=1;
    while(mode<=5 && modes[mode]!=std::string_view(argv[3])) ++mode;
    check(mode<=5);
    Producer p(Mode(mode),argv[4]);
    std::cerr<<"B "<<argv[1]<<' '<<argv[2]<<' '<<modes[mode]<<"\n";
    std::array<int,26> prompt{};
    int id=1000;
    for(int& token:prompt) token=id++;
    auto prefix=std::span(prompt).first(25);
    while(!prefix.empty()) {
        auto window=prefix.first(std::min(prefix.size(),size_t(TMax)));
        p.step("prefix",window);
        prefix=prefix.subspan(window.size());
        if(p.fault=="cancel") { p.run.poison(); check(false); }
    }
    int anchor=prompt.back(), count=0;
    std::ostringstream terminal;
    for(int pick:{321,322,2}) {
        p.step(count?"generation":"last_prompt",{&anchor,1},pick);
        terminal<<' '<<pick;
        ++count; anchor=pick;
        if(pick==2) break;
    }
    check(p.run.finalize(!p.pending && p.completed==p.seq*(Layers+1) && p.fault!="drain") && p.run.finished());
    std::cerr<<"E "<<(anchor==2?"eos":"cap")<<' '<<p.run.finished()<<' '<<prompt.size()<<' '<<count<<terminal.str()<<'\n';
    return 0;
} catch(const std::exception&) { return 1; }
