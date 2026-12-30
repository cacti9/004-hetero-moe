#include "kernels/protocol.hpp"
#include <array>
#include <chrono>
#include <condition_variable>
#include <future>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <vector>

static_assert(gate_overlap::a_page==512 && gate_overlap::b_page<4> ==576 && gate_overlap::b_page<8> ==1088);
namespace {
void need(bool ok) { if (!ok) throw std::runtime_error("ring protocol invariant failed"); }
struct Ring {
    unsigned ready=0, reserved=0, wr=0, rd=0, wwraps=0, rwraps=0, high=0;
    // -1 is unissued/unpublished; states for each slot are distinct.
    std::array<int,8> pending, fenced, visible;
    Ring() { pending.fill(-1); fenced.fill(-1); visible.fill(-1); }
};
struct Mock {
    unsigned cap, group, kt, nt, n, reads=0, barriers=0;
    std::vector<unsigned> order;
    std::array<Ring,2> rings;
    std::mutex mu;
    std::condition_variable changed;
    const std::chrono::seconds budget{2};
    void reserve(unsigned x,unsigned count) {
        std::unique_lock lock(mu);
        auto& c=rings[x];
        need(count==group && !c.reserved);
        need(changed.wait_for(lock,budget,[&]{return c.ready+count<=cap;}));
        need(c.wr%group==0 && c.wr+count<=cap);
        for (unsigned i=c.wr; i<c.wr+count; ++i) need(c.visible[i]<0 && c.pending[i]<0 && c.fenced[i]<0);
        c.reserved=count;
    }
    void read(unsigned x,unsigned page,unsigned slot) {
        std::lock_guard lock(mu);
        auto& c=rings[x];
        need(slot<c.reserved && c.wr+slot<cap);
        const auto i=c.wr+slot;
        need(c.pending[i]<0 && c.fenced[i]<0 && c.visible[i]<0);
        c.pending[i]=int(page); ++reads;
    }
    void barrier() {
        std::lock_guard lock(mu);
        unsigned count=0;
        for (auto& c:rings) for (unsigned i=0;i<cap;++i) if (c.pending[i]>=0) {
            need(c.fenced[i]<0 && c.visible[i]<0);
            c.fenced[i]=c.pending[i]; c.pending[i]=-1; ++count;
        }
        need(count==2*group); ++barriers;
    }
    void push(unsigned x,unsigned count) {
        std::lock_guard lock(mu);
        auto& c=rings[x];
        need(count==c.reserved && c.ready+count<=cap);
        for (unsigned i=c.wr;i<c.wr+count;++i) {
            need(c.pending[i]<0 && c.fenced[i]>=0 && c.visible[i]<0);
            c.visible[i]=c.fenced[i]; c.fenced[i]=-1;
        }
        c.reserved=0; c.ready+=count;
        if (c.ready>c.high) c.high=c.ready;
        c.wr+=count;
        if (c.wr==cap) {c.wr=0; ++c.wwraps;}
        changed.notify_all();
    }
    void wait(unsigned x,unsigned count) {
        std::unique_lock lock(mu);
        need(count==group && rings[x].rd+count<=cap);
        need(changed.wait_for(lock,budget,[&]{return rings[x].ready>=count;}));
    }
    void multiply(unsigned i) {
        std::lock_guard lock(mu);
        const auto& a=rings[0]; const auto& b=rings[1];
        need(i<group && a.ready>=group && b.ready>=group && a.rd+i<cap && b.rd+i<cap);
        const auto k=unsigned(order.size());
        need(a.visible[a.rd+i]==int(k) && b.visible[b.rd+i]==int(k*nt+n));
        order.push_back(k);
    }
    void pop(unsigned x,unsigned count) {
        std::lock_guard lock(mu);
        auto& c=rings[x];
        need(count==group && c.ready>=count && c.rd+count<=cap && order.size()%count==0);
        for (unsigned i=c.rd;i<c.rd+count;++i) {need(c.visible[i]>=0); c.visible[i]=-1;}
        c.ready-=count; c.rd+=count;
        if (c.rd==cap) {c.rd=0; ++c.rwraps;}
        changed.notify_all();
    }
    void prefill() {
        std::unique_lock lock(mu);
        need(changed.wait_for(lock,budget,[&]{return rings[0].ready==cap && rings[1].ready==cap;}));
    }
    void reserve_a(unsigned n){reserve(0,n);} void reserve_b(unsigned n){reserve(1,n);}
    void read_a(unsigned p,unsigned i){read(0,p,i);} void read_b(unsigned p,unsigned i){read(1,p,i);}
    void push_a(unsigned n){push(0,n);} void push_b(unsigned n){push(1,n);}
    void wait_a(unsigned n){wait(0,n);} void wait_b(unsigned n){wait(1,n);}
    void pop_a(unsigned n){pop(0,n);} void pop_b(unsigned n){pop(1,n);}
    void completed(bool reader_first) {
        need(order.size()==kt && reads==2*kt && barriers==kt/group);
        for (auto& c:rings) {
            need(!c.wr && !c.rd && !c.ready && !c.reserved && c.wwraps==kt/cap && c.rwraps==kt/cap);
            need(!reader_first || c.high==cap);
            for(unsigned i=0;i<cap;++i) need(c.pending[i]<0 && c.fenced[i]<0 && c.visible[i]<0);
        }
    }
};
template<unsigned mode,unsigned kt> void check(unsigned nt,unsigned n,bool first) {
    Mock m{gate_overlap::depth<mode>,gate_overlap::group<mode>,kt,nt,n};
    auto reader=[&]{gate_overlap::produce<mode>(m,kt,nt,n);};
    auto compute=[&]{gate_overlap::consume<mode,kt>(m);};
    if(first) {
        auto r=std::async(std::launch::async,reader);
        m.prefill(); compute(); r.get();
    } else {
        auto c=std::async(std::launch::async,compute);
        reader(); c.get();
    }
    m.completed(first);
}
template<unsigned mode> void run(){
    for(bool first:{false,true}) {
        for(unsigned n=0;n<160;++n) check<mode,72>(160,n,first);
        for(unsigned n=0;n<72;++n) check<mode,160>(72,n,first);
    }
}
}
int main(){
    run<2>();
    unsigned refused=0;
    for (unsigned bad=0;bad<3;++bad) {
        Mock m{8,8,16,72,71};
        try {
            m.reserve_a(bad==2 ? 4 : 8); m.reserve_b(8);
            for (unsigned i=0;i<8;++i){m.read_a(i,i);m.read_b(i*72+(bad==1 ? 0 : 71),i);}
            if (bad!=0) m.barrier();
            m.push_a(8); m.push_b(8); m.multiply(0);
        } catch(const std::runtime_error&) {++refused;}
    }
    need(refused==3);
    std::cout << "464 expert group8 traces passed; 3 corrupt traces refused\n";
}
