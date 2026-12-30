#include "api/dataflow/dataflow_api.h"

void kernel_main() {
    const auto aa = get_arg_val<uint32_t>(0), ba = get_arg_val<uint32_t>(1);
    const auto n = get_arg_val<uint32_t>(2), kt = get_arg_val<uint32_t>(3), nt = get_arg_val<uint32_t>(4);
    constexpr auto a_args = TensorAccessorArgs<0>();
    constexpr auto b_args = TensorAccessorArgs<a_args.next_compile_time_args_offset()>();
    const auto a = TensorAccessor(a_args, aa);
    const auto b = TensorAccessor(b_args, ba);
    for (uint32_t k = 0; k < kt; ++k) {
        cb_reserve_back(0, 1);
        noc_async_read_page(k, a, get_write_ptr(0));
        noc_async_read_barrier();
        cb_push_back(0, 1);
        cb_reserve_back(1, 1);
        noc_async_read_page(k * nt + n, b, get_write_ptr(1));
        noc_async_read_barrier();
        cb_push_back(1, 1);
    }
}
