#include <stdint.h>
#include "api/dataflow/dataflow_api.h"
void kernel_main() {
 const uint32_t ga=get_arg_val<uint32_t>(0), ua=get_arg_val<uint32_t>(1), nt=get_arg_val<uint32_t>(2);
 constexpr auto ga_args=TensorAccessorArgs<0>(); const auto g=TensorAccessor(ga_args,ga);
 constexpr auto ua_args=TensorAccessorArgs<ga_args.next_compile_time_args_offset()>(); const auto u=TensorAccessor(ua_args,ua);
 cb_reserve_back(0,1); noc_async_read_page(nt,g,get_write_ptr(0)); noc_async_read_barrier(); cb_push_back(0,1);
 cb_reserve_back(1,1); noc_async_read_page(nt,u,get_write_ptr(1)); noc_async_read_barrier(); cb_push_back(1,1);
}
