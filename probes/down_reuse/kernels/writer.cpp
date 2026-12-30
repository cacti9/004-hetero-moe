#include "api/dataflow/dataflow_api.h"
#include "jobs.hpp"

namespace {
template<class D> struct Writer {
    D dst;
    void store(unsigned n) {
        cb_wait_front(16,1);
        noc_async_write_page(n,dst,get_read_ptr(16));
        noc_async_write_barrier();
        cb_pop_front(16,1);
    }
};
}
void kernel_main() {
    constexpr auto args = TensorAccessorArgs<0>();
    const auto addr = get_arg_val<uint32_t>(0);
    Writer<decltype(TensorAccessor(args,addr))> w{TensorAccessor(args,addr)};
    down_reuse::write_jobs(w,{get_arg_val<uint32_t>(1),get_arg_val<uint32_t>(2)});
}
