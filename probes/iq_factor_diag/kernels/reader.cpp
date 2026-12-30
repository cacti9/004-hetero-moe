#include "api/dataflow/dataflow_api.h"

void kernel_main() {
    constexpr auto x_args = TensorAccessorArgs<0>();
    constexpr auto v_args = TensorAccessorArgs<x_args.next_compile_time_args_offset()>();
    constexpr auto m_args = TensorAccessorArgs<v_args.next_compile_time_args_offset()>();
    const auto x = TensorAccessor(x_args, get_arg_val<uint32_t>(0));
    const auto v = TensorAccessor(v_args, get_arg_val<uint32_t>(1));
    const auto m = TensorAccessor(m_args, get_arg_val<uint32_t>(2));
    for (unsigned slab = 0; slab < 2; ++slab) {
        cb_reserve_back(0, 8);
        cb_reserve_back(1, 8);
        cb_reserve_back(2, 1);
        const auto a = get_write_ptr(0), b = get_write_ptr(1), side = get_write_ptr(2);
        for (unsigned i = 0; i < 8; ++i) {
            noc_async_read_page(8*slab+i, x, a + 512*i);
            noc_async_read_page(8*slab+i, v, b + 320*i);
        }
        noc_async_read_page(slab, m, side);
        noc_async_read_barrier();
        cb_push_back(2, 1);
        cb_push_back(0, 8);
        cb_push_back(1, 8);
    }
}
