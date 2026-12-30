#include "api/dataflow/dataflow_api.h"

void kernel_main() {
    const auto addr = get_arg_val<uint32_t>(0), n = get_arg_val<uint32_t>(1);
    constexpr auto args = TensorAccessorArgs<0>();
    const auto dst = TensorAccessor(args, addr);
    cb_wait_front(16, 1);
    noc_async_write_page(n, dst, get_read_ptr(16));
    noc_async_write_barrier();
    cb_pop_front(16, 1);
}
