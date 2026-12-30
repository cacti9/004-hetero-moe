#pragma once
// Private Linux/x86 single-session receipt. No activation/weight values in diagnostics.
#include <bitset>
#include <mutex>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <immintrin.h>
#include <pthread.h>
#include <unistd.h>
#include "basalt/kernels/cpu/native_expert.hpp"

namespace lab266 {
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
    return f.gu_type==19 && f.up_type==19 && f.d_type==19 && f.gu_act==15 && f.d_act==15 &&
           f.n_embd==5120 && f.n_ff==2304 && f.n_ffk==2304 && f.gu_row==1000 && f.up_row==1000 &&
           f.d_row==450 && f.up_off==2304000 && f.down_off==4608000 && f.bytes==6912000 &&
           f.tail==0 && f.act_bytes==5840 && f.h_bytes==2628 && f.swiglu_limit==10.f &&
           f.gate_softcap==0 && f.up_softcap==0 && !f.gelu && !f.down_sectors && !f.sparse_down && f.relu2_cap==0;
}
inline bool fp_ok() noexcept {return (_mm_getcsr() & 0xffc0u)==0x1f80u;}
struct Stack {
    uintptr_t low,high;
    Stack() {
        pthread_attr_t attr; void* addr=nullptr; size_t size=0;
        if (pthread_getattr_np(pthread_self(),&attr) || pthread_attr_getstack(&attr,&addr,&size) ||
            pthread_attr_destroy(&attr) || !addr || size<1024*1024) std::_Exit(115);
        low=reinterpret_cast<uintptr_t>(addr); high=low+size;
    }
};
inline void stack_check() {
    static thread_local const Stack s;
    char local;
    auto x=reinterpret_cast<uintptr_t>(&local);
    if (x<s.low+262144 || x>=s.high) std::_Exit(115);
}
struct Ledger {
    const Mode mode=selected(std::getenv("LAB266_IQ1S_DOWN"));
    struct Entry {
        const float* h=nullptr;
        const uint8_t* blob=nullptr;
        float* out=nullptr;
        bool ready=false;
        std::bitset<5120> seen;
    } active[128];
    std::mutex lock;
    Count pools=0,joined=0,other=0,wide=0,expected=0,prepared=0,jobs=0,tasks=0,rows=0,treated=0;
    bool closed=false;
    void pool(bool start) {
        if (mode==Mode::disabled) return;
        std::lock_guard guard(lock);
        if (closed) std::_Exit(114);
        if (start) ++pools; else ++joined;
    }
    // Called from split_multi_batch before any GU publication or native format dispatch.
    void enumerate(const Fmt& f,int nt,const float* h,const uint8_t* blob,float* out) {
        if (mode==Mode::disabled) return;
        std::lock_guard guard(lock);
        if (closed || nt<1 || nt>8) std::_Exit(114);
        if (f.d_type!=19) {++other;return;}
        if (nt!=1) {++wide;return;}
        if (!geometry(f) || !h || !blob || !out || !fp_ok()) std::_Exit(118);
        Entry* empty=nullptr;
        for (auto& item:active) {
            if (item.h==h || item.out==out) std::_Exit(121);
            if (!item.h && !empty) empty=&item;
        }
        if (!empty) std::_Exit(121);
        *empty=Entry{h,blob,out,false,{}};
        ++expected;
    }
    void prepare(const Fmt& f,int nt,const float* h) {
        if (mode==Mode::disabled || f.d_type!=19 || nt!=1) return;
        std::lock_guard guard(lock);
        if (closed || !geometry(f) || !fp_ok()) std::_Exit(118);
        for (auto& item:active) if (item.h==h && h && !item.ready) {
            item.ready=true; ++prepared; return;
        }
        std::_Exit(121);
    }
    void finish(const float* h,const uint8_t* blob,float* out,int lo,int hi,bool change) {
        std::lock_guard guard(lock);
        if (closed || change!=(mode==Mode::treatment) || !fp_ok()) std::_Exit(118);
        for (auto& item:active) if (item.h==h && item.ready && item.blob==blob && item.out==out) {
            for (int i=lo;i<hi;++i) {
                if (item.seen[i]) std::_Exit(122);
                item.seen[i]=true;
            }
            ++tasks;rows+=hi-lo;
            if (change) treated+=hi-lo;
            if (item.seen.all()) {item.h=nullptr;item.out=nullptr;item.blob=nullptr;++jobs;}
            return;
        }
        std::_Exit(123);
    }
    void publish() {
        if (mode==Mode::disabled) return;
        std::lock_guard guard(lock);
        const bool change=mode==Mode::treatment;
        if (closed || !pools || pools!=joined || wide || !expected || jobs!=expected || jobs!=prepared ||
            rows!=jobs*5120 || treated!=(change?rows:0)) std::_Exit(124);
        closed=true;
        char s[384];
        int n=std::snprintf(s,sizeof(s),"LAB266 mode=%s joined=%llu other=%llu wide=%llu expected=%llu prepared=%llu jobs=%llu tasks=%llu rows=%llu treated=%llu\n",
            change?"treatment":"control",joined,other,wide,expected,prepared,jobs,tasks,rows,treated);
        if (n<=0 || n>=int(sizeof(s)) || ::write(STDERR_FILENO,s,n)!=n) std::_Exit(117);
    }
};
inline Ledger& state() {
    // Lifetime through process exit; no destructor receipt or dependency on static destruction order.
    static Ledger* const ledger=new Ledger;
    return *ledger;
}
bool apply(const uint8_t* matrix,const float* h,float* y,int lo,int hi) noexcept;
template<class Isa,class Stock>
inline bool range(const Fmt& f,int nt,const uint8_t* blob,const float* h,float* y,int lo,int hi,Isa isa,Stock stock) {
    auto& a=state();
    if (a.mode==Mode::disabled || f.d_type!=19 || nt!=1 || lo==hi) return false;
    if (!geometry(f) || !fp_ok() || !isa() || lo<0 || hi<=lo || hi>5120 || !blob || !h || !y) std::_Exit(119);
    stack_check();
    const bool change=a.mode==Mode::treatment;
    if (change) {
        if (!apply(blob+f.down_off,h,y,lo,hi)) std::_Exit(120);
    } else stock();
    a.finish(h,blob,y,lo,hi,change);
    return true;
}
}
