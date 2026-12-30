#include "api/dataflow/dataflow_api.h"

void kernel_main() {
    constexpr auto f_args = TensorAccessorArgs<0>();
    constexpr auto b_args = TensorAccessorArgs<f_args.next_compile_time_args_offset()>();
    const auto trace = TensorAccessor(f_args, get_arg_val<uint32_t>(0));
    const auto y = TensorAccessor(b_args, get_arg_val<uint32_t>(1));
    cb_wait_front(17, 4);
    for (unsigned i = 0; i < 4; ++i) noc_async_write_page(i, trace, get_read_ptr(17)+1024*i);
    noc_async_write_barrier();
    cb_pop_front(17, 4);
    cb_wait_front(16, 1);
    noc_async_write_page(0, y, get_read_ptr(16));
    noc_async_write_barrier();
    cb_pop_front(16, 1);
}
