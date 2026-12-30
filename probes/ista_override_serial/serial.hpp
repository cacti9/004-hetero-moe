#pragma once
#include "t158.hpp"  // unchanged provider, manifest and numerical row validation
#include <bit>
#include <utility>
#if defined(BASALT_T158) || defined(__FAST_MATH__) || (defined(__FINITE_MATH_ONLY__) && __FINITE_MATH_ONLY__)
#error T166 requires a separate finite-preserving build
#endif
namespace t166 {
using namespace t158;
enum class Mode { I=1, F=2, MSE=3, StepStock=4, ShadowI=5 };
struct Selection {
    Digest identity{}; // trusted keys-only mapping bound to opened pack, not a weight manifest
    std::array<std::pair<int,int>,3> keys{};
};
struct Layer {
    std::array<uint64_t,3> routed{};
    uint64_t main=0, applied=0;
    uint64_t matched() const { return routed[0]|routed[1]|routed[2]; }
};
struct Step {
    int64_t pos=0;
    int width=0;
    bool prompt=false;
    std::array<Layer,Layers> layer{};
};

// No wait word. Even a failed deferred launch cannot strand the ready CPU
// batch or the refill writers. check() consumes errors and drains all streams.
template<class Deferred,class Cpu,class Readers,class Check,class Sum,class Advance>
bool serial(Deferred deferred, Cpu cpu, Readers readers, Check check, Sum sum, Advance advance) {
    const bool overlap=deferred();
    cpu();
    const bool filled=readers();
    const bool drained=check();
    if (!overlap || !filled || !drained) return false;
    std::atomic_thread_fence(std::memory_order_release);
    sum();
    if (!check()) return false;
    advance();  // claims -> gap after the sum -> copy pump
    return check();
}

// This variant accepts a single complete CLI prompt prefix and only singles
// thereafter. Empty/partial/resumed prefixes or callbacks cannot masquerade as
// a completed prompt. The caller must separately bind token IDs and counts.
template<class Prompt>
bool whole(const Prompt& r) {
    return r.tokens && r.n_tokens>0 && r.pos==0 && !r.images && !r.n_images && !r.yield && !r.chunk_rows &&
           !r.beside && !r.between && !r.others && !r.stop && !r.more && !r.next_n && !r.next_tokens &&
           r.rows_after>=-1 && r.rows_after<=0 && (!r.total_tokens || r.total_tokens==r.n_tokens);
}
template<class Request>
bool single(const Request& r) {
    return r.tokens && r.n_tokens==1 && r.pos>0 && r.pos<INT64_MAX && !r.logits && !r.drawn_drafts &&
           !r.row_tokens && !r.tree_accepted && r.next_token;
}

class Run {
    std::atomic_flag claimed=ATOMIC_FLAG_INIT;
    Mode mode{};
    Selection selection{};
    Boundary provider;
    bool opened=false, bad=false, active=false, prepared=false, done=false;
    int next=0;
    float *host=nullptr, *device=nullptr;
    size_t capacity=0;
    Step scratch{}, committed{};
    int64_t position=0;
    bool decoded=false;
    bool applies() const { return mode!=Mode::ShadowI && mode!=Mode::StepStock; }
public:
    bool claim() { return !claimed.test_and_set(); } // before acquiring any binding
    bool reject(std::string& err) { bad=true; err="T166: invalid serial reference transaction"; return false; }
    void poison() { bad=true; }
    bool ready() const { return opened && !bad && !active && !done; }
    const Selection& keys() const { return selection; }
    const Step* last() const { return ready() && committed.width ? &committed : nullptr; }
    bool finished() const { return done && !bad; }
    bool open(Mode m, Selection stock, Binding b, std::string& err) {
        if (!claimed.test() || opened || bad) return reject(err);
        mode=m;
        if (m==Mode::StepStock) {
            if (stock.identity==Digest{} || b.provider) return reject(err);
            selection=stock;
        } else {
            const Arm a=m==Mode::ShadowI ? Arm::I : Arm(int(m));
            if (!provider.open(a,b,err)) return reject(err);
            selection.identity=b.expected.identity;
            for (int i=0;i<3;++i) selection.keys[i]={b.expected.keys[i].layer,b.expected.keys[i].expert};
        }
        for (int i=0;i<3;++i) {
            auto [l,e]=selection.keys[i];
            if (l<0 || l>=Layers || e<0 || e>=Experts || (i && selection.keys[i-1]>=selection.keys[i])) return reject(err);
        }
        opened=true;
        return true;
    }
    bool attach(float* h,float* d,size_t count,std::string& err) {
        if (!ready() || !h || !d || host || count!=2*Floats) return reject(err);
        host=h; device=d; capacity=count;
        return true;
    }
    bool banks(float* h,float* d) const { return h && d && h==host && d==device && capacity==2*Floats; }
    bool begin(int64_t pos,int t,bool prompt,std::string& err) {
        if (!ready() || !host || t<1 || t>TMax || pos!=position || pos>INT64_MAX-t ||
            (prompt ? decoded : (t!=1 || !position))) return reject(err);
        if (mode!=Mode::StepStock && !provider.begin(t,err)) return reject(err);
        scratch={pos,t,prompt,{}};
        next=0; active=true;
        return true;
    }
    bool prepare(int l,int t,int k,const int32_t* ids,const float* x,float* h,float* d,std::string& err) {
        if (bad || !active || prepared || l!=next || l>=Layers || t!=scratch.width || k!=K || !ids || !x ||
            !banks(h,d) || size_t(Floats)+size_t(t*K)*D>capacity) return reject(err);
        Layer& row=scratch.layer[l];
        for (int r=0;r<t*K;++r) {
            if (ids[r]<0 || ids[r]>=Experts) return reject(err);
            for (int j=r-r%K;j<r;++j) if (ids[j]==ids[r]) return reject(err);
            for (int i=0;i<3;++i) if (selection.keys[i]==std::pair{l,int(ids[r])}) row.routed[i]|=1ULL<<r;
        }
        Mask computed;
        if (mode!=Mode::StepStock && (!provider.run(l,t,k,ids,x,h+Floats,computed,err) || computed.bits!=row.matched()))
            return reject(err);
        prepared=true;
        return true;
    }
    bool choose(const float** pointers, int count, const float* main, std::string& err) {
        if (bad || !prepared || count!=scratch.width*K || !main || !pointers) return reject(err);
        auto& row=scratch.layer[next];
        for (int r=0;r<count;++r) {
            const uint64_t bit=1ULL<<r;
            if (pointers[r]==main+r*D) row.main|=bit;
            else if (pointers[r]!=device+r*D) return reject(err);
            const auto* ref=device+Floats+r*D;
            if (applies() && (row.matched()&bit)) pointers[r]=ref;
            if (pointers[r]==ref) row.applied|=bit;
        }
        if (row.applied!=(applies()?row.matched():0)) return reject(err);
        prepared=false; ++next;
        return true;
    }
    bool finish(bool success,std::string& err) {
        if (!success) { bad=true; return false; }
        if (!active || bad || prepared || next!=Layers || (mode!=Mode::StepStock && !provider.finish(true,err))) return reject(err);
        position+=scratch.width;
        decoded=!scratch.prompt;
        committed=scratch;
        active=false;
        return true;
    }
    bool finalize(bool drained) {
        if (!ready() || !decoded || !drained) bad=true;
        done=true;
        return !bad;
    }
};
#ifdef BASALT_T166
static_assert(BASALT_T166>=1 && BASALT_T166<=5);
inline constexpr Mode mode=Mode(BASALT_T166);
inline Run run;
#endif
} // namespace t166
