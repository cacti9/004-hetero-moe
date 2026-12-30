#include <cstdint>
#include "api/compute/compute_kernel_hw_startup.h"
#include "api/compute/matmul.h"
#include "api/compute/tile_move_copy.h"
#include "api/compute/clamped_silu_glu.h"
#include "hostdevcommon/kernel_structs.h"
void kernel_main() {
 constexpr auto g=tt::CBIndex::c_0; constexpr auto u=tt::CBIndex::c_1; constexpr auto out=tt::CBIndex::c_16;
 compute_kernel_hw_startup(g,u,out);
 copy_init(g);
 clamped_silu_glu_tile_init();
 cb_wait_front(g,1); cb_wait_front(u,1);
 tile_regs_acquire();
 copy_tile(g,0,0); copy_tile(u,0,1);
 clamped_silu_glu_tile(0,1,0);
 tile_regs_commit(); tile_regs_wait();
 cb_reserve_back(out,1); pack_tile(0,out); cb_push_back(out,1);
 tile_regs_release(); cb_pop_front(g,1); cb_pop_front(u,1);
}
