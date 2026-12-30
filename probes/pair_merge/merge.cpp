#include "api/dataflow/dataflow_api.h"
#include "page.hpp"

void kernel_main() {
    auto arg=[](unsigned i){ return get_arg_val<uint32_t>(i); };
    constexpr auto src=TensorAccessorArgs<0>();
    constexpr auto dst=TensorAccessorArgs<src.next_compile_time_args_offset()>();
    auto a=TensorAccessor(src,arg(0)), b=TensorAccessor(src,arg(1));
    auto z=TensorAccessor(dst,arg(2));
    // Private raw scratch: two contiguous 512 B pages in EACH CB.
    cb_reserve_back(0,2);
    cb_reserve_back(16,2);
    const auto ab=get_write_ptr(0), out=get_write_ptr(16);
    for (unsigned n=arg(3); n<160; n+=80) {
        noc_async_read_page(n,a,ab);
        noc_async_read_page(n,b,ab+512);
        noc_async_read_barrier();
        pair_sum::page(reinterpret_cast<volatile tt_l1_ptr unsigned*>(ab),
                       reinterpret_cast<volatile tt_l1_ptr unsigned*>(ab+512),
                       reinterpret_cast<volatile tt_l1_ptr unsigned*>(out),arg);
        noc_async_write_page(n,z,out);
        noc_async_write_barrier();
    }
}
