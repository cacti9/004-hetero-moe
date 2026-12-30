// Unbuilt BRISC sketch for the three down workloads ONLY. No launcher.
// Host verifies private CB2 (1 x 512 B), CB16 (1 x 512 B), nonzero low-byte
// mask, n<160, and distinct 64 B-page output of 160*popcount(mask) pages.
#include "api/dataflow/dataflow_api.h"
#include "pages.hpp"

void kernel_main() {
    constexpr auto args=TensorAccessorArgs<0>();
    const auto out=TensorAccessor(args,get_arg_val<uint32_t>(0));
    const auto n=get_arg_val<uint32_t>(1), mask=get_arg_val<uint32_t>(2);
    cb_reserve_back(2,1); // private writer scratch; never published
    cb_wait_front(16,1);
    invalidate_l1_cache();
    const auto src=get_read_ptr(16), buf=get_write_ptr(2);
    compact::writer(reinterpret_cast<const volatile tt_l1_ptr unsigned*>(src),
                    reinterpret_cast<volatile tt_l1_ptr unsigned*>(buf),mask,n,
        [&](unsigned page,unsigned offset){
            if(offset==0) asm volatile("fence" ::: "memory"); // order local stores
            noc_async_write_page(page,out,buf+offset);
        });
    noc_async_write_barrier();
    cb_pop_front(16,1);
}
