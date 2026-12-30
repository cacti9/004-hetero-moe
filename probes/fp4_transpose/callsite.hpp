#pragma once
// CPU-only projection descriptor and compute callsite adapted from T145.
// The protocol itself is unchanged; no SDK headers or device code.
#include "../fp4_expert/kernels/protocol.hpp"
#include <array>
#include <stdexcept>
#include <vector>

inline void need(bool ok) { if(!ok) throw std::runtime_error("trace mismatch"); }
using Args=std::vector<unsigned>;
struct Stage {
    unsigned role,kt,nt,base,count;
    Args reader_suffix,compute;
};
inline auto factory(unsigned transpose_b) {
    need(transpose_b<=1);
    std::vector<Stage> stages;
    auto stage=[&](unsigned role,unsigned kt,unsigned nt,unsigned base,unsigned count){
        Args ra,ca;
        if(kt){ra.push_back(2); ra.push_back(4); ca={kt,2,transpose_b};}
        stages.push_back({role,kt,nt,base,count,ra,ca});
    };
    stage(0,160,72,0,72);
    stage(1,160,72,0,72);
    stage(2,0,72,0,72);
    stage(3,72,160,0,110);
    stage(3,72,160,110,50);
    return stages;
}
static_assert(gate_overlap::a_page==512 && gate_overlap::b_page<4> ==576);
static_assert(gate_overlap::group<2> ==8 && gate_overlap::depth<2> ==8);

enum class SrcOrder { Regular,Reverse };
struct Reader {
    // Serialized producer transcript, not a concurrency or NoC model.
    unsigned t=0,nt,u,state=0;
    Args pages;
    void reserve_a(unsigned n){need(state++==0 && n==8);}
    void reserve_b(unsigned n){need(state++==1 && n==8);}
    void read_a(unsigned page,unsigned slot){need(state++==2 && slot==t%8 && page==t);}
    void read_b(unsigned page,unsigned slot){
        need(state==3 && slot==t%8 && page==t*nt+u);
        pages.push_back(page); ++t; state=t%8?2:4;
    }
    void barrier(){need(state++==4);}
    void push_a(unsigned n){need(state++==5 && n==8);}
    void push_b(unsigned n){need(state==6 && n==8); state=0;}
};
struct Trace {
    unsigned state=0,t=0,flag=9;
    const Args& pages;
    Args consumed;
    template<SrcOrder order> void compute_kernel_hw_startup(unsigned a,unsigned b,unsigned out){
        need(state++==0 && order==SrcOrder::Reverse && a==0 && b==1 && out==16);
    }
    void matmul_init(unsigned a,unsigned b,unsigned transpose=0){
        need(state++==1 && a==0 && b==1 && transpose<=1); flag=transpose;
    }
    void wait_a(unsigned n){need(state++==2 && n==8);}
    void wait_b(unsigned n){need(state++==3 && n==8);}
    void matmul_tiles(unsigned a,unsigned b,unsigned i,unsigned j,unsigned dst){
        need(state==4 && a==0 && b==1 && i==t%8 && j==i && dst==0);
        consumed.push_back(pages.at(t/8*8+j));
        if(++t%8==0) state=5;
    }
    void pop_a(unsigned n){need(state++==5 && n==8);}
    void pop_b(unsigned n){need(state==6 && n==8); state=2;}
    void multiply(unsigned i){matmul_tiles(0,1,i,i,0);}

    template<unsigned kt,unsigned arm,unsigned transpose_b> void kernel_main(){
        static_assert(arm==2 && transpose_b<=1);
        constexpr unsigned a=0,b=1,out=16;
        compute_kernel_hw_startup<SrcOrder::Reverse>(a,b,out);
        matmul_init(a,b,transpose_b);
        gate_overlap::consume<arm,kt>(*this);
        need(state==2 && t==kt && consumed==pages);
    }
    template<unsigned kt> void dispatch(const Stage& s){
        need(s.kt==kt && s.compute.size()==3 && s.compute[0]==kt && s.compute[1]==2);
        need(s.reader_suffix==Args{2,4});
        switch(s.compute[2]){
            case 0: kernel_main<kt,2,0>(); break;
            case 1: kernel_main<kt,2,1>(); break;
            default: throw std::runtime_error("invalid transpose");
        }
    }
};
