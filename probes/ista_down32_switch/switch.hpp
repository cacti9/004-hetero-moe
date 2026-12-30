#pragma once
// Private, x86 T041-derived experiment only. No new public engine flag or ABI.
#include <bitset>
#include <mutex>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <immintrin.h>
#include <unistd.h>
#include "basalt/kernels/cpu/native_expert.hpp"

namespace lab259 {
using Fmt=basalt::kernels::cpu::NativeFmt;
using Count=unsigned long long;
enum class Mode { disabled, control, treatment };
inline Mode selected(const char* x) noexcept {
    if (!x) return Mode::disabled;
    if (std::strcmp(x,"control")==0) return Mode::control;
    if (std::strcmp(x,"treatment")==0) return Mode::treatment;
    std::_Exit(116);
}
inline bool geometry(const Fmt& f) noexcept {
    // T050 ordinary v5 IQ1_S x IQ1_S; GGML IQ1_S=19, Q8_K=15.
    return f.gu_type==19 && f.up_type==19 && f.d_type==19 && f.gu_act==15 && f.d_act==15 &&
           f.n_embd==5120 && f.n_ff==2304 && f.n_ffk==2304 && f.gu_row==1000 && f.up_row==1000 &&
           f.d_row==450 && f.up_off==2304000 && f.down_off==4608000 && f.bytes==6912000 &&
           f.tail==0 && f.act_bytes==5840 && f.h_bytes==2628 && f.swiglu_limit==10.f &&
           f.gate_softcap==0 && f.up_softcap==0 && !f.gelu && !f.down_sectors && !f.sparse_down && f.relu2_cap==0;
}
inline bool fp_ok() noexcept {
    // nearest even, masked exceptions, no DAZ/FTZ; ignore sticky result flags
    return (_mm_getcsr() & 0xffc0u)==0x1f80u;
}
struct Accounting {
    const Mode mode;
    // Only the diagnostic uses this ledger. Each distinct h is shared by one job until the pool drains it.
    struct Entry { const float* key=nullptr; std::bitset<5120> seen; } active[128];
    std::mutex lock;
    Count jobs=0,tasks=0,rows=0,treated=0,complete=0;
    void begin(const float* h) {
        std::lock_guard guard(lock);
        Entry* empty=nullptr;
        for (auto& item:active) {
            if (item.key==h) std::_Exit(121);
            if (!item.key && !empty) empty=&item;
        }
        if (!empty || !h) std::_Exit(121);
        empty->key=h;
        empty->seen.reset();
        ++jobs;
    }
    void finish(const float* h,int lo,int hi,bool change) {
        std::lock_guard guard(lock);
        for (auto& item:active) if (item.key==h) {
            for (int i=lo;i<hi;++i) {
                if (item.seen[i]) std::_Exit(122);
                item.seen[i]=true;
            }
            ++tasks;
            rows+=hi-lo;
            if (change) treated+=hi-lo;
            if (item.seen.all()) {item.key=nullptr; ++complete;}
            return;
        }
        std::_Exit(123);
    }
    explicit Accounting(Mode m):mode(m){}
    ~Accounting(){
        if (mode==Mode::disabled) return;
        std::lock_guard guard(lock);
        if (jobs!=complete || rows!=jobs*5120 || treated!=(mode==Mode::treatment?rows:0)) std::_Exit(124);
        char s[192];
        int n=std::snprintf(s,sizeof(s),"LAB259 mode=%s jobs=%llu tasks=%llu rows=%llu treated=%llu\n",
            mode==Mode::control?"control":"treatment",jobs,tasks,rows,treated);
        if (n<=0 || n>=int(sizeof(s)) || ::write(STDERR_FILENO,s,n)!=n) std::_Exit(117);
    }
};
inline Accounting& state() {
    static Accounting a(selected(std::getenv("LAB259_IQ1S_DOWN")));
    return a;
}
inline bool eligible(Accounting& a, const Fmt& f, int nt) noexcept {
    if (a.mode==Mode::disabled || f.d_type!=19 || nt!=1) return false;
    // Unexpected type-19 job in this deliberately narrow experiment: reject the run.
    if (!geometry(f) || !fp_ok()) std::_Exit(118);
    return true;
}
inline void prepared(const Fmt& f,int nt,const float* h) {
    auto& a=state();
    if (eligible(a,f,nt)) a.begin(h);
}
// Definition compiled only with the T003 IQ AVX512 flags, not the baseline dispatcher.
bool apply(const uint8_t* matrix,const float* h,float* y,int lo,int hi) noexcept;
template<class Isa>
inline bool range(const Fmt& f,int nt,const uint8_t* blob,const float* h,float* y,int lo,int hi,Isa isa) {
    auto& a=state();
    if (!eligible(a,f,nt) || lo==hi) return false;
    if (!isa() || lo<0 || hi<=lo || hi>5120 || !blob || !h || !y) std::_Exit(119);
    const bool change=a.mode==Mode::treatment;
    if (change) {
        if (!apply(blob+f.down_off,h,y,lo,hi)) std::_Exit(120);
    }
    a.finish(h,lo,hi,change);
    return change;
}
}
