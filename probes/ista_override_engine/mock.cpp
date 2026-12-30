// Synthetic only. Nothing here is a provider for an engine build.
namespace basalt::models::deepseek41 { struct Pack {}; }
#include "provider.hpp"
#include <cassert>
#include <cstdio>
#include <vector>
using namespace t158;

static constexpr Digest id{10};
static Manifest manifest(Arm arm) {
    return {arm,id,{{{0,1,{20}},{0,3,{21}},{39,5,{22}}}}};
}
struct Toy final : Provider {
    bool valid=true;
    int fault=0;
    mutable int calls=0;
    bool attest(const Manifest& m) const noexcept override { return valid && m==manifest(m.arm); }
    bool compute(const Request& q, std::span<const float,D> x, std::span<float,D> y, Request& got) const noexcept override {
        ++calls;
        got=q;
        for (int d=0;d<D;++d) {
            if (calls==2 && fault==1 && d==D-1) continue;
            y[d]=x[d]+q.key.expert+10*static_cast<int>(q.arm);
        }
        if (calls!=2) return true;
        switch (fault) {
            case 2: return false;
            case 3: --got.step; break;
            case 4: got.destination=0; break;
            case 5: got.key.expert=2; break;
            case 6: got.key.layer=2; break;
            case 7: got.key.triple={}; break;
            case 8: got.arm=Arm::F; break;
            case 9: got.identity={}; break;
            case 10: y[0]=std::numeric_limits<float>::infinity(); break;
        }
        return true;
    }
};
struct Fixture {
    Toy toy;
    Boundary gate;
    std::string err;
    Mask mask;
    std::array<int32_t,TMax*K> ids;
    std::vector<float> x = std::vector<float>(D*TMax);
    std::vector<float> rows = std::vector<float>(2*Floats+1,-111);
    std::vector<float> gpu = std::vector<float>(Floats,777);
    float* bank() { return rows.data()+Floats; }
    Fixture() {
        for(int r=0;r<TMax*K;++r) ids[r]=(r+r/K)%K;
        for(int t=0;t<TMax;++t) for(int d=0;d<D;++d) x[t*D+d]=float(t)+float(d%32)/32;
    }
    bool open(Arm arm=Arm::I) { return gate.open(arm,{manifest(arm),&toy},err); }
    bool run(int l=0,int t=1,int k=K) { return gate.run(l,t,k,ids.data(),x.data(),bank(),mask,err); }
};

void sweep(Arm arm) {
    Fixture f;
    assert(f.open(arm));
    int expected=0;
    for (int t=1;t<=8;++t) {
        assert(f.gate.begin(t,f.err));
        for (int l=0;l<Layers;++l) {
            assert(f.run(l,t));
            uint64_t bits=0;
            for (int token=0;token<t;++token) {
                float observed=0,oracle=0;
                for (int k=0;k<K;++k) {
                    const int r=token*K+k,e=f.ids[r];
                    bool chosen=(l==0 && (e==1 || e==3)) || (l==39 && e==5);
                    if (chosen) { ++expected; bits|=uint64_t{1}<<r; }
                    for (int d : {0,D/2,D-1}) {
                        const float want=f.x[token*D+d]+e+10*static_cast<int>(arm);
                        // Host jobs and device hits have different native results;
                        // both pointers must be ignored on a selected route.
                        for (const auto* native : {f.rows.data()+r*D,f.gpu.data()+r*D}) {
                            const auto* p=f.mask.pick(r,f.bank(),native);
                            assert(p==(chosen ? f.bank()+r*D : native));
                            assert(p[d]==(chosen ? want : native[d]));
                        }
                    }
                    const auto* native=(k%2 ? f.gpu.data() : f.rows.data())+r*D;
                    observed+=(k+1)*f.mask.pick(r,f.bank(),native)[0];
                    oracle+=(k+1)*(chosen ? token+e+10*static_cast<int>(arm) : native[0]);
                }
                assert(observed+7 == oracle+7); // toy shared result
            }
            assert(f.mask.bits==bits);
            assert(std::all_of(f.rows.begin(),f.rows.begin()+Floats,[](float x){return x==-111;}));
            assert(f.rows.back()==-111);
        }
        assert(f.gate.finish(true,f.err) && f.gate.ready());
    }
    assert(expected==108 && f.toy.calls==expected);
    assert(!f.open(arm)); // one claim for the entire process lifetime
}

void negatives() {
    std::string err;
    for (int n=0;n<=8;++n) {
        Toy t;
        auto m=manifest(Arm::I);
        switch (n) {
            case 0: t.valid=false; break;
            case 1: m.arm=Arm::F; break;
            case 2: m.identity={}; break;
            case 3: m.keys[1]=m.keys[0]; break;
            case 4: m.keys[0].expert=-1; break;
            case 5: m.keys[2].layer=40; break;
            case 6: m.keys[2].triple={}; break;
            case 7: m.keys[2].expert=384; break;
            case 8: m.keys[2].triple={99}; break;
        }
        Boundary b;
        assert(!b.open(Arm::I,{m,&t},err) && !b.ready() && !b.begin(1,err));
    }
    for (Arm a:{Arm::I,Arm::F,Arm::MSE}) {
        Boundary b;
        assert(!b.open(a,verified_binding({},a),err));
    }
    for (int fault=1;fault<=10;++fault) {
        Fixture f;
        f.toy.fault=fault;
        assert(f.open() && f.gate.begin(1,err));
        assert(!f.run() && !f.mask.bits && f.toy.calls==2); // no partial publication
        assert(!f.gate.finish(true,err) && !f.gate.begin(1,err));
    }
    for (int n=0;n<=9;++n) {
        Fixture f;
        assert(f.open() && f.gate.begin(1,err));
        switch (n) {
            case 0: f.ids[5]=-1; break;
            case 1: f.ids[5]=384; break;
            case 2: f.ids[5]=1; break;
            case 3: f.x[0]=std::numeric_limits<float>::quiet_NaN(); break;
            case 4: assert(!f.run(1)); break;
            case 5: assert(!f.run(0,2)); break;
            case 6: assert(!f.run(0,1,5)); break;
            case 7: assert(!f.gate.finish(true,err)); break;
            case 8: assert(!f.gate.finish(false,err)); break;
            case 9: assert(!f.gate.begin(1,err)); break;
        }
        assert(!f.run() && !f.mask.bits && !f.gate.ready());
    }
    for (int n:{0,9}) {
        Fixture f;
        assert(f.open() && !f.gate.begin(n,err));
    }
}
int main() {
    for (Arm a:{Arm::I,Arm::F,Arm::MSE}) sweep(a);
    negatives();
    std::puts("PASS: 3 arms x 8 widths x 40 layers; 324 selected rows; manifest, receipt, abort and guard negatives");
}
