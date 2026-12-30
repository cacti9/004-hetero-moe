#include "api/dataflow/dataflow_api.h"
#include "protocol.hpp"

namespace {
constexpr auto b_offset = TensorAccessorArgs<0>().next_compile_time_args_offset();
constexpr auto bits = get_compile_time_arg_val(TensorAccessorArgs<b_offset>().next_compile_time_args_offset()+1);
static_assert(bits==4 || bits==8);
template <class A, class B> struct Reader {
    A a; B b;
    uint32_t xa = 0, xb = 0;
    void reserve_a(unsigned n) { cb_reserve_back(0, n); xa = get_write_ptr(0); }
    void reserve_b(unsigned n) { cb_reserve_back(1, n); xb = get_write_ptr(1); }
    void read_a(unsigned page, unsigned slot) { noc_async_read_page(page, a, xa + slot * gate_overlap::a_page); }
    void read_b(unsigned page, unsigned slot) { noc_async_read_page(page, b, xb + slot * gate_overlap::b_page<bits>); }
    void barrier() { noc_async_read_barrier(); }
    void push_a(unsigned n) { cb_push_back(0, n); }
    void push_b(unsigned n) { cb_push_back(1, n); }
};
}
void kernel_main() {
    const auto aa = get_arg_val<uint32_t>(0), ba = get_arg_val<uint32_t>(1);
    const auto n = get_arg_val<uint32_t>(2), kt = get_arg_val<uint32_t>(3), nt = get_arg_val<uint32_t>(4);
    constexpr auto a_args = TensorAccessorArgs<0>();
    constexpr auto b_args = TensorAccessorArgs<a_args.next_compile_time_args_offset()>();
    constexpr auto arm = get_compile_time_arg_val(b_args.next_compile_time_args_offset());
    static_assert(arm == OVERLAP_ARM);
    Reader<decltype(TensorAccessor(a_args, aa)), decltype(TensorAccessor(b_args, ba))> reader{
        TensorAccessor(a_args, aa), TensorAccessor(b_args, ba)};
    gate_overlap::produce<arm>(reader, kt, nt, n);
}
