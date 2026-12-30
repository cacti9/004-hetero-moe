#include "api/compute/compute_kernel_hw_startup.h"
#include "api/compute/matmul.h"
#include "api/compute/pack.h"
#include "api/compute/reg_api.h"
#include "hostdevcommon/kernel_structs.h"
#include "protocol.hpp"

namespace {
constexpr auto a = tt::CBIndex::c_0, b = tt::CBIndex::c_1, out = tt::CBIndex::c_16;
struct Compute {
    void wait_a(unsigned n) { cb_wait_front(a, n); }
    void wait_b(unsigned n) { cb_wait_front(b, n); }
    void multiply(unsigned i) { matmul_tiles(a, b, i, i, 0); }
    void pop_a(unsigned n) { cb_pop_front(a, n); }
    void pop_b(unsigned n) { cb_pop_front(b, n); }
};
}
void kernel_main() {
    constexpr auto kt = get_compile_time_arg_val(0);
    constexpr auto arm = get_compile_time_arg_val(1);
    static_assert(arm == OVERLAP_ARM);
    compute_kernel_hw_startup<SrcOrder::Reverse>(a, b, out);
    matmul_init(a, b);
    tile_regs_acquire(); // ordinary clean-entry DST contract; does not clear
    Compute compute;
    gate_overlap::consume<arm, kt>(compute);
    tile_regs_commit(); tile_regs_wait();
    cb_reserve_back(out, 1);
    pack_tile(0, out);
    cb_push_back(out, 1);
    tile_regs_release();
}
