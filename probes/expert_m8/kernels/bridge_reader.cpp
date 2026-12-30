#include "api/dataflow/dataflow_api.h"
#include "bridge.hpp"

template<class T> inline void expand(unsigned cb, const T& source, unsigned n) {
    static_assert(MEM_ZEROS_SIZE >= bridge::half);
    cb_reserve_back(cb,1);
    const auto dst = get_write_ptr(cb);
    bridge::faces([&](unsigned small, unsigned full) {
        noc_async_read(source.get_noc_addr(n,small), dst+full, bridge::half);
    });
    bridge::padding([&](unsigned full) {
        noc_async_read(get_noc_addr(MEM_ZEROS_BASE), dst+full, bridge::half);
    });
    noc_async_read_barrier();
    cb_push_back(cb,1);
}
void kernel_main() {
    constexpr auto g = TensorAccessorArgs<0>();
    constexpr auto u = TensorAccessorArgs<g.next_compile_time_args_offset()>();
    const auto n = get_arg_val<uint32_t>(2);
    expand(0, TensorAccessor(g,get_arg_val<uint32_t>(0)),n);
    expand(1, TensorAccessor(u,get_arg_val<uint32_t>(1)),n);
}
