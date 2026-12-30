// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "bh_gsq_abi.h"
#include <bit>

namespace nano_fw {
constexpr uint32_t nt = BH_NANO_MAX_TOKENS;
constexpr uint32_t max_cmd = sizeof(BhMoeLayerHeader) + BH_NANO_MAX_EXPERTS*sizeof(BhMoeExpertEntry);
constexpr uint32_t h_bytes = nt*4096u*2u;
constexpr uint32_t h_local = BH_MOE_H_ADDR;
constexpr uint32_t h_packed = BH_IQ3_UNPACK_ADDR; // BFP4 uses no IQ3 expansion
constexpr uint32_t h_stage(unsigned e) { return BH_WIDE_IN_ADDR + (e&1u)*h_bytes; }
static_assert(max_cmd <= BH_MOE_CMD_BYTES && BH_DMA_CMD_OFFSET + max_cmd <= BH_DMA_TOTAL_BYTES);
static_assert(nt*768u*2u <= BH_INPUT_BYTES && nt*768u*2u <= BH_DMA_OUT_OFFSET);
static_assert(nt*768u*4u <= BH_DMA_DONE_OFFSET - BH_DMA_OUT_OFFSET);
static_assert(BH_GATHER_ADDR + nt*768u*4u <= h_stage(0));
static_assert(h_stage(1)+h_bytes <= h_local && h_local + nt*48u*2u <= BH_MOE_ACC_ADDR);
static_assert(BH_MOE_ACC_ADDR + nt*16u*4u <= BH_L1_END);
static_assert(BH_STAGE_ADDR + 3u*BH_STAGE_BYTES <= h_packed && h_packed+h_bytes <= BH_OUTPUT_ADDR);
static_assert(BH_OUTPUT_ADDR + nt*48u*4u <= BH_MOE_TMP8_ADDR);
static_assert(BH_MOE_XPACK_ADDR + nt*768u*2u <= BH_EXT_RUN_TABLE_ADDR);
static_assert(bh_chunk_bytes(BH_FMT_BFP4,4096u) <= BH_STAGE_BYTES);
static_assert(BH_NANO_BASE + uint64_t(BH_NANO_SLOTS)*BH_NANO_SLOT_BYTES <= BH_DRAM_CHANNEL_BYTES);

inline bool valid(const BhMoeLayerHeader &h, const BhMoeExpertEntry *entries, unsigned bytes) {
    if (!h.num_tokens || h.num_tokens>nt || !h.num_experts || h.num_experts>BH_NANO_MAX_EXPERTS ||
        h.k_in!=768 || h.out_rows!=768 || h.flags || h.swiglu_lim_bits ||
        bytes!=sizeof(h)+h.num_experts*sizeof(*entries)) return false;
    uint8_t counts[nt]{};
    for (unsigned i=0;i<h.num_experts;++i) {
        const auto &e=entries[i];
        if (e.run_gu || e.run_dn!=1 || e.flags || !e.n_tok || e.n_tok>h.num_tokens ||
            e.dram_delta_gu!=e.dram_delta_dn || e.dram_delta_gu%BH_NANO_SLOT_BYTES ||
            e.dram_delta_gu>=BH_NANO_SLOTS*BH_NANO_SLOT_BYTES) return false;
        unsigned seen=0;
        for (unsigned b=0;b<e.n_tok;++b) {
            unsigned t=e.tok_idx[b];
            if (t>=h.num_tokens || (seen & (1u<<t)) || ++counts[t]>10u ||
                (std::bit_cast<uint32_t>(e.weight[b]) & 0x7f800000u)==0x7f800000u) return false;
            seen |= 1u<<t;
        }
    }
    return true;
}
}
