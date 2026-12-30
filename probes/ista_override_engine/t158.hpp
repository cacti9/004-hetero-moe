#pragma once
// No file parser, plug-in loader, accelerator or fallback to a different arm.
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <limits>
#include <span>
#include <string>

namespace t158 {
constexpr int D=5120, K=6, TMax=8, Layers=40, Experts=384;
constexpr int Floats = D*K*TMax;
using Digest = std::array<uint8_t,32>;
enum class Arm { I=1, F=2, MSE=3 };
struct Key {
    int layer=-1, expert=-1;
    Digest triple{}; // binds key, arm, gate/up/down, arithmetic, format and clamp
    bool operator==(const Key&) const = default;
};
struct Manifest {
    Arm arm{};
    Digest identity{}; // pack, ordered subset, variant, decoder and arithmetic
    std::array<Key,3> keys{};
    bool operator==(const Manifest&) const = default;
};
struct Request {
    Arm arm{};
    Digest identity{};
    Key key{};
    uint64_t step=0;
    int destination=-1;
    bool operator==(const Request&) const = default;
};
struct Provider {
    // Verify independently pinned inputs against the opened pack BEFORE success.
    virtual bool attest(const Manifest&) const noexcept = 0;
    // Blocking, no retained pointers. Receipt is derived from the actual bundle.
    virtual bool compute(const Request&, std::span<const float,D>, std::span<float,D>, Request& receipt) const noexcept = 0;
    virtual ~Provider() = default;
};
struct Binding { Manifest expected{}; const Provider* provider=nullptr; };
struct Mask {
    uint64_t bits=0;
    bool selected(int r) const { return r>=0 && r<K*TMax && (bits & (uint64_t{1}<<r)); }
    const float* pick(int r, const float* reference, const float* native) const {
        return selected(r) ? reference + r*D : native;
    }
};

// Exactly one Session for the process, serialized calls on its command owner.
class Boundary {
    std::atomic_flag claimed = ATOMIC_FLAG_INIT;
    Binding b;
    bool healthy=false, active=false;
    int width=0, next=0;
    uint64_t sequence=0;
    static bool finite(float v) { return std::isfinite(v); }
public:
    bool reject(std::string& err) {
        healthy=false;
        err="T158: unsupported session, missing verification or invalid reference result";
        return false;
    }
    bool open(Arm arm, Binding input, std::string& err) {
        if (claimed.test_and_set()) { err="T158: only one session per process"; return false; }
        const auto& m=input.expected;
        if (!input.provider || m.arm!=arm || (arm!=Arm::I && arm!=Arm::F && arm!=Arm::MSE) || m.identity==Digest{})
            return reject(err);
        int previous=-1;
        for (const Key& k:m.keys) {
            if (k.layer<0 || k.layer>=Layers || k.expert<0 || k.expert>=Experts || k.triple==Digest{}) return reject(err);
            const int index=k.layer*Experts+k.expert;
            if (index<=previous) return reject(err);
            previous=index;
        }
        if (!input.provider->attest(m)) return reject(err);
        b=input;
        return healthy=true;
    }
    bool ready() const { return healthy && !active; }
    bool begin(int t, std::string& err) {
        if (!ready() || t<1 || t>TMax || ++sequence==0) return reject(err);
        width=t; next=0; active=true;
        return true;
    }
    bool finish(bool ok, std::string& err) {
        if (!ok) { healthy=false; return false; } // preserve native diagnostic
        if (!healthy || !active || next!=Layers) return reject(err);
        active=false;
        return true;
    }
    bool run(int layer, int t, int k, const int32_t* ids, const float* x,
             float* bank, Mask& mask, std::string& err) {
        mask={};
        if (!healthy || !active || layer!=next || layer>=Layers || t!=width || k!=K || !ids || !x || !bank)
            return reject(err);
        for (int r=0;r<t*K;++r) {
            if (ids[r]<0 || ids[r]>=Experts) return reject(err);
            for (int p=r-r%K;p<r;++p) if (ids[p]==ids[r]) return reject(err);
        }
        Mask staged;
        for (int r=0;r<t*K;++r) for (const auto& key:b.expected.keys) {
            if (key.layer!=layer || key.expert!=ids[r]) continue;
            std::span<const float,D> input(x+(r/K)*D,D);
            std::span<float,D> output(bank+r*D,D);
            if (!std::all_of(input.begin(),input.end(),finite)) return reject(err);
            std::fill(output.begin(),output.end(),std::numeric_limits<float>::quiet_NaN());
            const Request want{b.expected.arm,b.expected.identity,key,sequence,r};
            Request actual;
            if (!b.provider->compute(want,input,output,actual) || actual!=want ||
                !std::all_of(output.begin(),output.end(),finite)) return reject(err);
            staged.bits |= uint64_t{1}<<r;
        }
        ++next;
        mask=staged;
        return true;
    }
};

#ifdef BASALT_T158
static_assert(BASALT_T158>=1 && BASALT_T158<=3);
inline Boundary boundary;
#endif
} // namespace t158
