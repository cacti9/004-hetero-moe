// Standalone synthetic test: never links CUDA, Basalt or a pack reader.
#include "serial.hpp"
#include <cassert>
#include <cstdio>
#include <vector>
using namespace t166;
namespace {
constexpr Selection subset{{9},{{{0,7},{0,8},{39,9}}}};
struct Fake final: Provider {
    Manifest m{};
    mutable int calls=0;
    bool fail=false;
    bool attest(const Manifest& a) const noexcept override { return a==m; }
    bool compute(const Request& q,std::span<const float,D> x,std::span<float,D> y,Request& receipt) const noexcept override {
        ++calls;
        assert(x[0]==float(q.destination/K+1));
        std::fill(y.begin(),y.end(),x[0]+int(m.arm));
        receipt=q;
        return !fail;
    }
};
struct Test {
    Fake fake;
    Run run;
    std::string e;
    std::vector<float> h=std::vector<float>(2*Floats+2,-8), d=h, main=h, x=h;
    int32_t ids[K*TMax]{};
    const float* rp[K*TMax]{};
    Mode mode;
    Test(Mode m=Mode::I,bool attach=true):mode(m) {
        fake.m.arm=m==Mode::ShadowI ? Arm::I : Arm(int(m));
        fake.m.identity={1};
        for(int i=0;i<3;++i) fake.m.keys[i]={subset.keys[i].first,subset.keys[i].second,{uint8_t(i+1)}};
        assert(run.claim() && !run.claim());
        assert(run.open(m,subset,m==Mode::StepStock?Binding{}:Binding{fake.m,&fake},e));
        if(attach) assert(run.attach(h.data()+1,d.data()+1,2*Floats,e));
        for(int j=0;j<TMax;++j) x[j*D]=j+1;
        for(int i=0;i<K*TMax;++i) ids[i]=i%K+4;
    }
    bool prepare(int l,int t) { return run.prepare(l,t,K,ids,x.data(),h.data()+1,d.data()+1,e); }
    void play(int64_t pos,int t,bool prompt) {
        assert(run.begin(pos,t,prompt,e));
        assert(!run.last());
        bool pending=false;
        for(int l=0;l<Layers;++l) {
            const bool allmain=l%2==0;
            assert(!pending);
            for(int r=0;r<t*K;++r) {
                ids[r]=4+r%K+(pos==8?20:0);
                rp[r]=(allmain || r%3==0?main.data():d.data()+1)+r*D;
            }
            assert(prepare(l,t));
            assert(run.choose(rp,t*K,main.data(),e));
            std::string order;
            assert(serial([&]{order+='E';return true;},[&]{order+='C';},[&]{order+='R';return true;},
                [&]{order+='D';pending=false;return true;},[&]{
                    assert(order=="ECRD"); pending=true; order+='S';
                    for(int r=0;r<t*K;++r) {
                        bool hit=(l==0 && (ids[r]==7 || ids[r]==8)) || (l==39 && ids[r]==9);
                        bool apply=hit && int(mode)<=3;
                        const auto* native=(allmain || r%3==0?main.data():d.data()+1)+r*D;
                        assert(rp[r]==(apply?d.data()+1+Floats+r*D:native));
                        if(hit && mode!=Mode::StepStock) assert(h[Floats+(r+1)*D]==r/K+1+int(fake.m.arm));
                    }
                },[&]{assert(!pending); order+="PGP";}));
            assert(order=="ECRDSDPGPD");
        }
        assert(!pending && run.finish(true,e));
        const Step& step=*run.last();
        int matched=0,applied=0;
        for(const Layer& l:step.layer) {
            matched+=std::popcount(l.matched()); applied+=std::popcount(l.applied);
        }
        assert(matched==(pos==8?0:3*t) && applied==(int(mode)<=3?matched:0));
        if(!pos) assert(step.layer[39].matched()&(1ULL<<47));
        assert(h.front()==-8 && h.back()==-8 && h[Floats]==-8);
    }
};
void failures() {
    for(int fault=0;fault<5;++fault) {
        int drain=2; bool joined=false, read=false, sum=false, pump=false;
        assert(!serial([&]{return fault!=0;},[&]{joined=true;},[&]{read=true;return fault!=1;},
                       [&]{return fault!=drain++;},[&]{sum=true;},[&]{pump=true;}));
        assert(joined && read && sum==(fault>=3) && pump==(fault==4));
    }
    { Test a; a.fake.fail=true; assert(a.run.begin(0,1,true,a.e) && !a.prepare(0,1) && !a.run.last()); }
    { Test a(Mode::I,false); assert(!a.run.attach(a.h.data(),a.d.data(),2*Floats-1,a.e)); }
    { Test a; assert(a.run.begin(0,8,true,a.e) && a.prepare(0,8)); assert(!a.run.choose(a.rp,48,a.main.data(),a.e)); }
    { Test a; assert(a.run.begin(0,8,true,a.e) && !a.run.finish(true,a.e)); }
    { Test a; assert(!a.run.begin(1,1,true,a.e)); }
    { Test a; a.play(0,8,true); assert(!a.run.finalize(true)); }
    { Test a; a.play(0,8,true); a.play(8,1,false); assert(!a.run.finalize(false) && !a.run.finished()); }
    { Run a; std::string e; assert(a.claim() && !a.open(Mode::StepStock,{},{},e)); }
    { Run a; std::string e; assert(a.claim() && !a.open(Mode::ShadowI,{},{},e)); }
    struct Prompt {
        bool tokens=true,images=false,n_images=false,yield=false,chunk_rows=false,beside=false,between=false,
             others=false,stop=false,more=false,next_n=false,next_tokens=false;
        int n_tokens=25,pos=0,rows_after=0,total_tokens=0;
    } p;
    assert(whole(p)); p.stop=true; assert(!whole(p)); p.stop=false; p.total_tokens=26; assert(!whole(p));
    p.total_tokens=0; p.more=true; assert(!whole(p)); p.more=false; p.rows_after=1; assert(!whole(p));
    struct Decode { bool tokens=true,logits=false,drawn_drafts=false,row_tokens=false,tree_accepted=false,next_token=true;
                    int n_tokens=1; int64_t pos=25; } r;
    assert(single(r)); r.logits=true; assert(!single(r)); r.n_tokens=8; assert(!single(r));
}
}
int main() {
    for(int m=1;m<=5;++m) {
        Test a{Mode(m)}; int pos=0;
        for(int t:{8,8,8,1,1,1,1}) { a.play(pos,t,pos<25); pos+=t; }
        assert(pos==28 && a.fake.calls==(m==4?0:60) && a.run.finalize(true) && a.run.finished());
        std::printf("mode=%d rows=28 opportunities=6720 matched=60 applied=%d computed=%d\n",m,m<=3?60:0,a.fake.calls);
    }
    failures();
    std::puts("serial order, controls, guard bands, request and drain failures passed");
}
