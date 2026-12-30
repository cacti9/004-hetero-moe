#include "api/compute/compute_kernel_hw_startup.h"
#include "api/compute/matmul.h"
#include "api/compute/pack.h"
#include "api/compute/experimental/reg_api.h"
#include "hostdevcommon/kernel_structs.h"
#include "handoff.hpp"

namespace {
constexpr auto a = tt::CBIndex::c_0, b = tt::CBIndex::c_1, out = tt::CBIndex::c_16;
struct Compute {
    void acquire_clear() { tile_regs_acquire_math_clear(); }
    void wait_a(unsigned n) { cb_wait_front(a,n); }
    void wait_b(unsigned n) { cb_wait_front(b,n); }
    void multiply(unsigned i) { matmul_tiles(a,b,i,i,0); }
    void pop_a(unsigned n) { cb_pop_front(a,n); }
    void pop_b(unsigned n) { cb_pop_front(b,n); }
    void commit_wait() { tile_regs_commit(); tile_regs_wait(); }
    void release() { tile_regs_release_math_clear(); }
    void commit_pack_release() {
        commit_wait();
        cb_reserve_back(out,1);
        pack_tile(0,out);
        cb_push_back(out,1);
        release();
    }
};
}
void kernel_main() {
    static_assert(DST_ACCUM_MODE && DST_SYNC_MODE == DstSync::SyncHalf);
    compute_kernel_hw_startup<SrcOrder::Reverse>(a,b,out);
    matmul_init(a,b);
    Compute c;
    down_handoff::run(c,get_arg_val<uint32_t>(0));
}
