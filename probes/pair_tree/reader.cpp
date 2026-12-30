// Source-only Blackhole RISCV_1 / dedicated NoC1 reader; not admitted or built.
#include "api/dataflow/dataflow_api.h"
#include "protocol.hpp"
namespace {
template<class A,class B> struct Reader {
    A a; B b; const pair_tree::Args& args; unsigned xa=0,xb=0;
    void reserve_a(unsigned n){cb_reserve_back(0,n); xa=get_write_ptr(0);}
    void reserve_b(unsigned n){cb_reserve_back(1,n); xb=get_write_ptr(1);}
    void read_a(unsigned p,unsigned s){noc_async_read_page(p,a,xa+s*pair_tree::AP);}
    void read_b(unsigned p,unsigned s){noc_async_read_page(p,b,xb+s*pair_tree::BP);}
    void read_barrier(){noc_async_read_barrier();}
    void atomic_barrier(){noc_async_atomic_barrier();}
    void wait(unsigned s,unsigned v){noc_semaphore_wait(reinterpret_cast<volatile tt_l1_ptr uint32_t*>(get_semaphore(args.sem[s])),v);}
    void inc(unsigned p,unsigned s){noc_semaphore_inc<false>(get_noc_addr(args.xy[p][0],args.xy[p][1],get_semaphore(args.sem[s]),noc_index),1);}
    void pull(unsigned p,unsigned k,unsigned m){noc_async_read(get_noc_addr(args.xy[p][0],args.xy[p][1],xa+k*pair_tree::AP,noc_index),xa+k*pair_tree::AP,m*pair_tree::AP);}
    void push_a(unsigned n){cb_push_back(0,n);}
    void push_b(unsigned n){cb_push_back(1,n);}
};
}
void kernel_main(){
    pair_tree::Args x{};
    x.a=get_arg_val<uint32_t>(0); x.b=get_arg_val<uint32_t>(1); x.n=get_arg_val<uint32_t>(2);
    x.k=get_arg_val<uint32_t>(3); x.nt=get_arg_val<uint32_t>(4); x.g=get_arg_val<uint32_t>(5); x.rank=get_arg_val<uint32_t>(6);
    for(unsigned i=0;i<4;++i) x.sem[i]=get_arg_val<uint32_t>(7+i);
    for(unsigned i=0;i<11;++i){x.xy[i][0]=get_arg_val<uint32_t>(11+2*i); x.xy[i][1]=get_arg_val<uint32_t>(12+2*i);}
    constexpr auto aa=TensorAccessorArgs<0>();
    constexpr auto ba=TensorAccessorArgs<aa.next_compile_time_args_offset()>();
    constexpr auto arm=get_compile_time_arg_val(ba.next_compile_time_args_offset());
    static_assert(arm==2);
    Reader<decltype(TensorAccessor(aa,x.a)),decltype(TensorAccessor(ba,x.b))> r{TensorAccessor(aa,x.a),TensorAccessor(ba,x.b),x};
    pair_tree::produce(r,x);
}
