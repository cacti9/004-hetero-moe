#include "api/compute/compute_kernel_hw_startup.h"
#include "api/compute/matmul.h"
#include "api/compute/pack.h"
#include "api/compute/reg_api.h"
#include "hostdevcommon/kernel_structs.h"

void kernel_main() {
    constexpr auto a = tt::CBIndex::c_0, b = tt::CBIndex::c_1, out = tt::CBIndex::c_16;
    constexpr uint32_t kt = get_compile_time_arg_val(0);
    static_assert(kt == 1 || kt == 160);
    compute_kernel_hw_startup<SrcOrder::Reverse>(a, b, out);
    matmul_init(a, b);
    // Assumes clean entry as in T039; acquire waits for ownership, not a clear.
    tile_regs_acquire();
    for (uint32_t k = 0; k < kt; ++k) {
        cb_wait_front(a, 1);
        cb_wait_front(b, 1);
        matmul_tiles(a, b, 0, 0, 0);
        cb_pop_front(a, 1);
        cb_pop_front(b, 1);
    }
    tile_regs_commit();
    tile_regs_wait();
    cb_reserve_back(out, 1);
    pack_tile(0, out);
    cb_push_back(out, 1);
    tile_regs_release();
}
