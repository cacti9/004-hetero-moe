// T112: T108 direct V correction plus two stored prefixes and diagnostic packs.
#include "api/compute/compute_kernel_hw_startup.h"
#include "api/compute/matmul.h"
#include "api/compute/tile_move_copy.h"
#include "api/compute/pack.h"
#include "api/compute/reg_api.h"
#include "hostdevcommon/kernel_structs.h"
#ifdef TRISC_MATH
#include "llk_math_eltwise_sfpu_common.h"
#include "sfpi.h"
#endif

namespace {
constexpr auto a = tt::CBIndex::c_0, b = tt::CBIndex::c_1;
constexpr auto side = tt::CBIndex::c_2, out = tt::CBIndex::c_16;
constexpr auto trace = tt::CBIndex::c_17;
constexpr unsigned kt = get_compile_time_arg_val(0), rows = get_compile_time_arg_val(1);
static_assert(kt == 16 && (rows == 1 || rows == 8));
#ifdef TRISC_PACK
static_assert(pack_src_format[17] == 0 && pack_dst_format[17] == 0);
static_assert(pack_tile_size[17] == 1024 && pack_tile_face_r_dim[17] == 8);
#endif
static_assert(DST_ACCUM_MODE);
#if defined(TRISC_UNPACK) || defined(TRISC_MATH)
static_assert(UnpackToDestEn && unpack_src_format[2] == 0 && unpack_dst_format[2] == 0);
static_assert(unpack_tile_size[2] == 4096 && unpack_tile_num_faces[2] == 4);
#endif
#ifdef TRISC_MATH
static_assert(MATH_FIDELITY == MathFidelity::HiFi4);

// Adapt BH rmsnorm product-slot clear: first two faces only, fixed bank offset.
// Matmul can change ADDR_MOD_1; use invariant ADDR_MOD_7 (zero advance).
template<unsigned slot> ALWI void clear_top() {
    TTI_STALLWAIT(p_stall::STALL_MATH, p_stall::WAIT_SFPU);
    math::set_dst_write_addr<DstTileShape::Tile32x32, UnpackDestination::SrcRegs>(slot);
    TTI_ZEROACC(p_zeroacc::CLR_16, 1, 0, ADDR_MOD_7, 4 * slot);
    TTI_ZEROACC(p_zeroacc::CLR_16, 1, 0, ADDR_MOD_7, 4 * slot + 1);
}

// Absolute offsets below are DEST rows relative to the acquired bank, not sfpi::dst_reg indices.
template<unsigned col, unsigned band, unsigned scale> ALWI void update(unsigned sum) {
    constexpr unsigned dst = col + 4 * band;
    TT_SFPLOAD(p_sfpu::LREG4, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, sum + 2 * band);
    TTI_SFPLOAD(p_sfpu::LREG5, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, 64 + dst);
    TTI_SFPLOAD(p_sfpu::LREG6, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, dst);
    TTI_SFPMAD(scale + 1, p_sfpu::LREG4, p_sfpu::LREG5, p_sfpu::LREG5, 0);
    TTI_SFPNOP;
    TTI_SFPMAD(scale, p_sfpu::LREG5, p_sfpu::LREG6, p_sfpu::LREG6, 0);
    TTI_SFPNOP;
    TTI_SFPSTORE(p_sfpu::LREG6, sfpi::SFPSTORE_MOD0_FMT_FP32, ADDR_MOD_7, dst);
}

template<unsigned col, unsigned scale> ALWI void stripe(unsigned meta, unsigned sum) {
    // Four identical blocks -> four independent rows, each repeated across sub-vectors.
    TT_SFPLOAD(p_sfpu::LREG0, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, meta + col);
    TT_SFPLOAD(p_sfpu::LREG1, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, meta + col);
    TT_SFPLOAD(p_sfpu::LREG2, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, meta + col);
    TT_SFPLOAD(p_sfpu::LREG3, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, meta + col);
    TTI_SFPTRANSP(0, 0, 0, 0);
    update<col, 0, scale>(sum);
    if constexpr (rows == 8) update<col, 1, scale>(sum);
}

template<unsigned src, unsigned dest, unsigned pos> ALWI void save_block() {
    TTI_SFPLOAD(p_sfpu::LREG0, sfpi::SFPLOAD_MOD0_FMT_FP32, ADDR_MOD_7, src + pos);
    TTI_SFPSTORE(p_sfpu::LREG0, sfpi::SFPSTORE_MOD0_FMT_FP32, ADDR_MOD_7, dest + pos);
}
template<unsigned src, unsigned dest> ALWI void save_prefix() {
    _llk_math_eltwise_sfpu_start_(0);
    save_block<src,dest,0>();  save_block<src,dest,2>();
    save_block<src,dest,4>();  save_block<src,dest,6>();
    save_block<src,dest,16>(); save_block<src,dest,18>();
    save_block<src,dest,20>(); save_block<src,dest,22>();
    TTI_STALLWAIT(p_stall::STALL_MATH, p_stall::WAIT_SFPU);
    _llk_math_eltwise_sfpu_done_();
}

template<unsigned scale> ALWI void fold(unsigned pair, unsigned parity) {
    const unsigned meta = 128 + 4 * pair;
    const unsigned sum = 128 + 32 + 16 * parity + 4 * pair;
    _llk_math_eltwise_sfpu_start_(0);
    stripe<0, scale>(meta, sum);
    stripe<2, scale>(meta, sum);
    stripe<16, scale>(meta, sum);
    stripe<18, scale>(meta, sum);
    TTI_STALLWAIT(p_stall::STALL_MATH, p_stall::WAIT_SFPU);
    _llk_math_eltwise_sfpu_done_();
}
#endif
}

void kernel_main() {
    compute_kernel_hw_startup<SrcOrder::Reverse>(a, b, trace); // SrcA=B, SrcB=A
    MATH((ckernel::llk_math_sfpu_init_once()));
    tile_regs_acquire();
    MATH((clear_top<0>()));
#ifdef TRISC_MATH
    TTI_STALLWAIT(p_stall::STALL_SFPU | p_stall::STALL_SYNC, p_stall::MATH);
#endif
    for (unsigned k = 0; k < kt; k += 8) {
        cb_wait_front(side, 1);
        reconfig_data_format_srca(b, side);
        copy_init(side);
        copy_tile(side, 0, 2);
        cb_pop_front(side, 1);
        reconfig_data_format_srca(side, b);
        matmul_init(a, b);
        cb_wait_front(a, 8);
        cb_wait_front(b, 8);
#pragma GCC unroll 0
        for (unsigned p = 0; p < 4; ++p) {
            MATH((clear_top<1>()));
            matmul_tiles(a, b, 2*p, 2*p, 1);
            MATH((fold<0>(p, 0)));
            if (k == 8 && p == 0) { MATH((save_prefix<0,224>())); } // prefix 8 -> slot 3 bottom
            MATH((clear_top<1>()));
            matmul_tiles(a, b, 2*p+1, 2*p+1, 1);
            MATH((fold<2>(p, 1)));
        }
        if (k == 0) { MATH((save_prefix<0,192>())); } // prefix 7 -> slot 3 top
        cb_pop_front(a, 8);
        cb_pop_front(b, 8);
    }
    MATH((save_prefix<224,128>())); // retire dead side tile; promote prefix 8 for M8 pack
    tile_regs_commit();
    tile_regs_wait();
    cb_reserve_back(trace, 4);
    pack_tile(3, trace); // Y after g=7, held across the CB wrap
    pack_tile(2, trace); // Y after g=8
    pack_tile(1, trace); // P at g=15 before correction
    pack_tile(0, trace); // final Y
    cb_push_back(trace, 4);
    pack_reconfig_data_format(out);
    cb_reserve_back(out, 1);
    pack_tile(0, out);
    cb_push_back(out, 1);
    tile_regs_release();
}
