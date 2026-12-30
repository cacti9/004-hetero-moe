#include "api/dataflow/dataflow_api.h"
#include "bridge.hpp"

void kernel_main() {
    constexpr auto args = TensorAccessorArgs<0>();
    const auto dst = TensorAccessor(args,get_arg_val<uint32_t>(0));
    const auto n = get_arg_val<uint32_t>(1);
    cb_wait_front(16,1);
    const auto src = get_read_ptr(16);
    bridge::faces([&](unsigned small,unsigned full) {
        noc_async_write(src+full,dst.get_noc_addr(n,small),bridge::half);
    });
    noc_async_write_barrier();
    cb_pop_front(16,1);
}
