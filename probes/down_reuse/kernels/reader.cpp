#include "api/dataflow/dataflow_api.h"
#include "jobs.hpp"

namespace {
template<class A, class B> struct Reader {
    A a; B b;
    uint32_t xa = 0, xb = 0;
    void reserve_a(unsigned n) { cb_reserve_back(0,n); xa = get_write_ptr(0); }
    void reserve_b(unsigned n) { cb_reserve_back(1,n); xb = get_write_ptr(1); }
    void read_a(unsigned p, unsigned i) { noc_async_read_page(p,a,xa+i*gate_overlap::a_page); }
    void read_b(unsigned p, unsigned i) { noc_async_read_page(p,b,xb+i*gate_overlap::b_page); }
    void barrier() { noc_async_read_barrier(); }
    void push_a(unsigned n) { cb_push_back(0,n); }
    void push_b(unsigned n) { cb_push_back(1,n); }
};
}
void kernel_main() {
    constexpr auto a = TensorAccessorArgs<0>();
    constexpr auto b = TensorAccessorArgs<a.next_compile_time_args_offset()>();
    const auto aa = get_arg_val<uint32_t>(0), ba = get_arg_val<uint32_t>(1);
    Reader<decltype(TensorAccessor(a,aa)), decltype(TensorAccessor(b,ba))> r{
        TensorAccessor(a,aa), TensorAccessor(b,ba)};
    down_reuse::read_jobs(r,{get_arg_val<uint32_t>(2),get_arg_val<uint32_t>(3)});
}
