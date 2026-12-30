// One output tile per core. Runtime K/N permit gate/up and down.
#include <stdint.h>
#include "api/dataflow/dataflow_api.h"
void kernel_main() {
 const uint32_t aa=get_arg_val<uint32_t>(0), ba=get_arg_val<uint32_t>(1);
 const uint32_t nt=get_arg_val<uint32_t>(2), kt_count=get_arg_val<uint32_t>(3), nt_count=get_arg_val<uint32_t>(4);
 constexpr auto a_args=TensorAccessorArgs<0>(); const auto a=TensorAccessor(a_args,aa);
 constexpr auto b_args=TensorAccessorArgs<a_args.next_compile_time_args_offset()>(); const auto b=TensorAccessor(b_args,ba);
 for(uint32_t kt=0;kt<kt_count;++kt) {
  cb_reserve_back(0,1); noc_async_read_page(kt,a,get_write_ptr(0)); noc_async_read_barrier(); cb_push_back(0,1);
  cb_reserve_back(1,1); noc_async_read_page(kt*nt_count+nt,b,get_write_ptr(1)); noc_async_read_barrier(); cb_push_back(1,1);
 }
}
