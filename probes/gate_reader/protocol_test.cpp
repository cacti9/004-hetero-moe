#include "kernels/protocol.hpp"
#include <array>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <future>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <vector>

namespace {
void need(bool ok) { if (!ok) throw std::runtime_error("CB protocol invariant failed"); }
struct Ring {
    unsigned used=0, reserved=0, w=0, r=0, writes=0, reads=0;
    std::array<int,4> pending{-1,-1,-1,-1}, visible{-1,-1,-1,-1};
};
struct Mock {
    unsigned cap, kt, nt, n, barriers=0, reads=0;
    std::array<Ring,2> cb;
    std::vector<unsigned> k_order;
    std::mutex mutex;
    std::condition_variable changed;
    void reserve(unsigned x,unsigned count) {
        std::unique_lock l(mutex);
        auto& c=cb[x];
        need(count == cap && !c.reserved);
        need(changed.wait_for(l,std::chrono::seconds(2),[&]{return c.used==0;}));
        need(c.w == 0); // whole ring, contiguous region with no split across wrap
        c.reserved=count; c.pending.fill(-1); c.visible.fill(-1);
    }
    void read(unsigned x,unsigned global,unsigned slot) {
        std::lock_guard l(mutex);
        auto& c=cb[x];
        need(slot<c.reserved && c.w+slot<cap && c.pending[slot]==-1 && c.visible[slot]==-1);
        c.pending[slot]=int(global);
        ++reads;
    }
    void barrier() {
        std::lock_guard l(mutex);
        unsigned seen=0;
        for (auto& c:cb) for (unsigned slot=0;slot<cap;++slot) if (c.pending[slot]>=0) {
            need(c.visible[slot]==-1); c.visible[slot]=c.pending[slot]; c.pending[slot]=-1; ++seen;
        }
        need(seen>0); ++barriers;
    }
    void push(unsigned x,unsigned count) {
        std::lock_guard l(mutex);
        auto& c=cb[x];
        need(count==c.reserved && !c.used);
        for (unsigned j=0;j<count;++j) need(c.pending[j]==-1 && c.visible[j]>=0);
        c.used=count; c.reserved=0; c.w+=count;
        need(c.w==cap); c.w=0; ++c.writes;
        changed.notify_all();
    }
    void wait(unsigned x,unsigned count) {
        std::unique_lock l(mutex);
        need(count==cap);
        need(changed.wait_for(l,std::chrono::seconds(2),[&]{return cb[x].used==count;}));
    }
    void multiply(unsigned i) {
        std::lock_guard l(mutex);
        auto &a=cb[0],&b=cb[1];
        need(a.used==cap && b.used==cap && i<cap && a.r+i<cap && b.r+i<cap);
        unsigned expected=k_order.size();
        need(a.visible[a.r+i]==int(expected) && b.visible[b.r+i]==int(expected*nt+n));
        k_order.push_back(expected);
    }
    void pop(unsigned x,unsigned count) {
        std::lock_guard l(mutex);
        auto& c=cb[x];
        need(count==cap && c.used==cap);
        c.used=0; c.r+=count;
        need(c.r==cap); c.r=0; ++c.reads;
        changed.notify_all();
    }
    void reserve_a(unsigned n){reserve(0,n);} void reserve_b(unsigned n){reserve(1,n);}
    void read_a(unsigned p,unsigned s){read(0,p,s);} void read_b(unsigned p,unsigned s){read(1,p,s);}
    void push_a(unsigned n){push(0,n);} void push_b(unsigned n){push(1,n);}
    void wait_a(unsigned n){wait(0,n);} void wait_b(unsigned n){wait(1,n);}
    void pop_a(unsigned n){pop(0,n);} void pop_b(unsigned n){pop(1,n);}
    void completed(unsigned expected_barriers) {
        need(k_order.size()==kt && reads==2*kt && barriers==expected_barriers);
        for (auto& c:cb) need(c.w==0 && c.r==0 && !c.used && !c.reserved && c.writes==kt/cap && c.reads==kt/cap);
    }
};
template<unsigned mode,unsigned kt> void check(unsigned nt,unsigned n,bool reader_first) {
    Mock m{gate_reader::group<mode>,kt,nt,n};
    auto reader=[&]{gate_reader::produce<mode>(m,kt,nt,n);};
    auto compute=[&]{gate_reader::consume<mode,kt>(m);};
    // Exercise wait-before-publish and reserve-before-consume entry orders.
    if (reader_first) {
        auto r=std::async(std::launch::async,reader); compute(); r.get();
    } else {
        auto c=std::async(std::launch::async,compute); reader(); c.get();
    }
    m.completed(mode==0 ? 2*kt : kt/m.cap);
}
template<unsigned n> void run() {
    for (bool first:{false,true}) {
        check<n,8>(1,0,first);
        for(unsigned owner=0; owner<72; ++owner) check<n,160>(72,owner,first);
    }
}
}
int main() {
    run<0>(); run<1>(); run<2>();
    unsigned refused=0;
    for (bool wrong_page:{false,true}) {
        Mock m{1,8,72,71};
        m.reserve_a(1); m.reserve_b(1); m.read_a(0,0); m.read_b(wrong_page ? 0 : 71,0);
        if(wrong_page) m.barrier();
        try { m.push_a(1); m.push_b(1); m.multiply(0); }
        catch(const std::runtime_error&) { ++refused; }
    }
    need(refused==2);
    std::cout << "438 shared-protocol producer/consumer cases (2 startup orders, all 72 full-K owners), 2 corrupt traces refused\n";
}
