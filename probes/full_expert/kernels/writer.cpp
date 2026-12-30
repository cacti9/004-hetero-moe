// SPDX-License-Identifier: Apache-2.0
// Draft only: output slot nt is disjoint for each core; not device compiled.
#include <stdint.h>
#include "api/dataflow/dataflow_api.h"
void kernel_main() {
    const uint32_t address=get_arg_val<uint32_t>(0), nt=get_arg_val<uint32_t>(1);
    constexpr auto args=TensorAccessorArgs<0>();
    const auto out=TensorAccessor(args,address);
    cb_wait_front(16,1); noc_async_write_page(nt,out,get_read_ptr(16));
    noc_async_write_barrier(); cb_pop_front(16,1);
}
