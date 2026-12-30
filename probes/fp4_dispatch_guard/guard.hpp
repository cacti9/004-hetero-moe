#pragma once
// Standalone T154 process only. All calls and snapshots on one host thread.
#include <cstdint>
#include <stdexcept>
#include <string>

namespace t161 {
struct Counts { std::uint64_t iq19=0, mx39=0; };
Counts snapshot(); // Defined by the patched iq_kernels.cu only. No CUDA calls.

inline void need(bool pass, const char* why) {
    if (!pass) throw std::runtime_error(why);
}
inline void checked(int status, const char* api) {
    if (status) throw std::runtime_error(std::string(api)+" CUDA status "+std::to_string(status));
}
inline void image(int major, int minor, int ptx, int binary) {
    need(major==12 && minor==0 && ptx==120 && binary==120,"unexpected dependent launch device/image");
}
inline void defaults(bool old, bool v1, int gu2, int phase, bool dependents) {
    need(!old && !v1 && gu2==2 && phase==0 && dependents,"nondefault grouped launch");
}
template<class Layout>
void shape(const Layout& l, float limit, std::int64_t n, std::int64_t e, std::int64_t grid) {
    const int t=l.gu_type;
    need((t==19 || t==39) && l.up_type==t && l.d_type==t && l.n_embd==5120 && l.n_ff==2304 &&
         !l.colmajor_down && !l.down_sectors && !l.gelu && l.relu2_cap==0 && l.gate_softcap==0 &&
         l.up_softcap==0 && l.swiglu_limit==0 && limit==10 && grid==0,"unexpected T154 layout");
    const unsigned plane=t==19 ? 2304000 : 6266880;
    need(l.gu_row==plane/2304 && l.up_row==l.gu_row && l.d_row==plane/5120 && l.up_off==plane &&
         l.down_off==2*plane && l.bytes==3*plane,"unexpected T154 stride");
    need((n==1 || (t==19 && (n==3 || n==4))) && (e==n || e==2*n || e==4*n || e==8*n),"unexpected T154 caps");
}
// Markers live at actual launch sites, not at the outer type switch.
struct State {
    Counts calls{};
    int active=0, stage=0;
    void begin(int t) {
        need(!active && (t==19 || t==39),"invalid dispatch begin");
        active=t;
    }
    void gu(int t) {
        need(active==t && stage==0,"unexpected gate/up");
        stage=1;
    }
    void clamp() {
        need(active && stage==1,"missing expected gate/up or extra clamp");
        stage=2;
    }
    void down(int t) {
        need(active==t && stage==2,"missing dependent clamp or wrong down");
        stage=3;
    }
    void finish() {
        need(active && stage==3,"missing expected dependent down");
        ++(active==19 ? calls.iq19 : calls.mx39);
        active=stage=0;
    }
    Counts read() const {
        need(!active,"incomplete dispatch");
        return calls;
    }
};
} // namespace t161
