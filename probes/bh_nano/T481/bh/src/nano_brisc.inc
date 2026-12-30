// SPDX-License-Identifier: Apache-2.0
// Nano W1 [4096,768], capped relu^2, W2 [768,4096]. Fixed-grid volatile overlay.
#include "nano_validate.h"

static void nano_gather(unsigned tile, unsigned coord, unsigned src, unsigned dst,
                        unsigned rows, unsigned bytes, unsigned stride) {
    FENCE_L1();
    for (unsigned b=0; b<rows; ++b, src+=bytes, dst+=stride) {
        if (tile) noc_write_bulk_on(NOC0_BASE,coord,dst,src,bytes);
        else for (unsigned j=0;j<bytes;j+=4u) PHYS_WR32(dst+j,PHYS_RD32(src+j));
    }
    if (tile) noc_wait_writes_on(NOC0_BASE);
    FENCE_L1();
}

static void nano_join(unsigned offset, unsigned token, unsigned err) {
    for (unsigned t=1;t<120;++t) {
        BH_WAIT(PHYS_RD32(BH_DONE_SLOTS_ADDR+t*16u+offset)==token,0x10000000u,err|t);
    }
    FENCE_L1();
}

[[gnu::noinline]] static void exec_nano(unsigned tile, unsigned tiles, unsigned bytes, unsigned seq) {
    using namespace nano_fw;
    if (tiles!=120u || tile>=tiles || !seq || bytes>max_cmd || bytes<128u || (bytes-32u)%96u)
        fail_stop(0xBAD48101u);
    const unsigned coord = PHYS_RD32(BH_TILE0_COORD_ADDR);
    const unsigned host = PHYS_RD32(BH_HOST_PCIE_COORD_ADDR);
    const uint64_t dma = (uint64_t(PHYS_RD32(BH_HOST_DMA_HI_ADDR))<<32) | PHYS_RD32(BH_HOST_DMA_LO_ADDR);
    const bool leader = tile && !(tile%BH_BCAST_GROUP) && !PHYS_RD32(BH_MCAST_COUNT_ADDR);
    if (!tile && dma) noc_read_wide_bulk(host,dma+BH_DMA_CMD_OFFSET,BH_MOE_CMD_ADDR,bytes);
    FENCE_L1();
    auto *h=reinterpret_cast<BhMoeLayerHeader *>(BH_MOE_CMD_ADDR);
    const auto *entries=reinterpret_cast<const BhMoeExpertEntry *>(h+1);
    if (!valid(*h,entries,bytes)) fail_stop(0xBAD48102u);
    const unsigned T=h->num_tokens, E=h->num_experts;
    const unsigned in_bytes=T*1536u, out_bytes=T*3072u;
    if (!tile) {
        if (dma) noc_read_wide_bulk(host,dma+BH_DMA_IN_OFFSET,BH_INPUT_ADDR,in_bytes);
        h->reserved1=g_moe_sync_seq;
        g_moe_sync_seq+=E;
    }
    if (!tile || leader) {
        PHYS_WR32(BH_BCAST_BUF_ADDR,BH_SLAVE_OP_NANO);
        PHYS_WR32(BH_BCAST_BUF_ADDR+4u,bytes);
        PHYS_WR32(BH_BCAST_BUF_ADDR+8u,0u);
        PHYS_WR32(BH_BCAST_BUF_ADDR+12u,seq);
        FENCE_L1();
        if (!tile) tree_bcast_master(tiles,BH_MOE_CMD_ADDR,bytes,BH_INPUT_ADDR,in_bytes,BH_SLAVE_RUN_ADDR,BH_BCAST_BUF_ADDR);
        else tree_bcast_leader(tile,tiles,BH_MOE_CMD_ADDR,bytes,BH_INPUT_ADDR,in_bytes,BH_SLAVE_RUN_ADDR,BH_BCAST_BUF_ADDR);
    }
    const auto *run=reinterpret_cast<const BhGsqRun *>(BH_EXT_RUN_TABLE_ADDR);
    for (unsigned i=0;i<2;++i) {
        const auto want=bh_nano_run(tile,i,PHYS_RD32(BH_DRAM_COORDS_ADDR+4u*(tile%8u)));
        const auto &r=run[i];
        if (r.dram_addr!=want.dram_addr || r.dram_coord!=want.dram_coord || r.format_flags!=want.format_flags ||
            r.strips!=want.strips || r.k!=want.k || r.input_offset || r.output_offset!=want.output_offset)
            fail_stop(0xBAD48103u);
    }
    const auto &up=run[0], &dn=run[1];
    if (dn.strips) for (unsigned j=0;j<T*64u;j+=4u) PHYS_WR32(BH_MOE_ACC_ADDR+j,0u);
    if (T>1) pack8_bf16_sync(BH_INPUT_ADDR,BH_MOE_XPACK_ADDR,48u,T,1536u,nullptr);
    for (unsigned i=0;i<E;++i) {
        const auto &e=entries[i];
        const unsigned n=e.n_tok, width=up.strips*16u, stage=h_stage(i);
        const unsigned token=0x80000000u|((h->reserved1+i+1u)&0x7fffffffu);
        // Only gather requested rows from the full W1 SrcB group. All K tiles are shared.
        if (n==1) matvec_mixed_run(&up,e.dram_delta_gu,true,BH_INPUT_ADDR+1536u*e.tok_idx[0]);
        else matvec_mixed_run_packed8(&up,e.dram_delta_gu,n,BH_MOE_XPACK_ADDR,e.tok_idx,BH_MOE_TMP8_ADDR);
        wait_tensix(WAIT_UNPACK0|WAIT_UNPACK1|WAIT_PACK|WAIT_FPU|WAIT_SFPU);
        const unsigned padded=(n*width+63u)&~63u;
        for (unsigned j=n*width;j<padded;++j) PHYS_WR32(BH_OUTPUT_ADDR+j*4u,0u);
        FENCE_L1();
        sfpu_swiglu_vec_bf16_core<true>(BH_OUTPUT_ADDR,0u,h_local,padded,0u);
        sfpu_swiglu_restore_mvmul_state();
        // Ping pong: a fast zero-DN tile may produce i+1 while tile 0 consumes i.
        // Publication of i+1 requires *all* tiles past i, so i+2 can reuse i safely.
        nano_gather(tile,coord,h_local,stage+up.output_offset*2u,n,width*2u,8192u);
        if (!tile) nano_join(4u,token,0xBAD48200u);
        else {
            send_done_slot_on(NOC0_BASE,coord,tile,0u,token);
            BH_WAIT(PHYS_RD32(BH_MOE_SYNC_ADDR)==token,0x10000000u,0xBAD48300u|tile);
            FENCE_L1();
        }
        if (!tile || leader) {
            PHYS_WR32(BH_MOE_SYNC_BUF_ADDR,token);
            PHYS_WR32(BH_MOE_SYNC_BUF_ADDR+4u,0u);
            PHYS_WR32(BH_MOE_SYNC_BUF_ADDR+8u,0u);
            PHYS_WR32(BH_MOE_SYNC_BUF_ADDR+12u,0u);
            FENCE_L1();
            if (!tile) tree_bcast_master(tiles,stage,n*8192u,0u,0u,BH_MOE_SYNC_ADDR,BH_MOE_SYNC_BUF_ADDR);
            else tree_bcast_leader(tile,tiles,stage,n*8192u,0u,0u,BH_MOE_SYNC_ADDR,BH_MOE_SYNC_BUF_ADDR);
        }
        if (!dn.strips) continue; // Only skip W2; never skip a rendezvous.
        if (n==1) matvec_mixed_run(&dn,e.dram_delta_dn,true,stage);
        else {
            pack8_bf16_sync(stage,h_packed,256u,n,8192u,nullptr);
            matvec_mixed_run_packed8(&dn,e.dram_delta_dn,n,h_packed,nullptr,BH_MOE_TMP8_ADDR);
        }
        moe_accum_down_local(16u,n,e.tok_idx,e.weight);
    }
    if (dn.strips) nano_gather(tile,coord,BH_MOE_ACC_ADDR,BH_GATHER_ADDR+dn.output_offset*4u,T,64u,3072u);
    // Slave GO bookkeeping is not executed on this path. Refresh every tile
    // before publishing success, including the 72 workers with no W2 strips.
    const uint32_t bad_stack=check_stack_canary();
    PHYS_WR32(BH_STACK_CANARY_STATUS,bad_stack);
    FENCE_L1();
    if (bad_stack) fail_stop(0xBAD48500u|tile);
    if (tile) {
        send_done_slot_on(NOC0_BASE,coord,tile,seq,0u);
        return;
    }
    nano_join(0u,seq,0xBAD48400u);
    if (dma) {
        noc_write_wide_bulk(host,dma+BH_DMA_OUT_OFFSET,BH_GATHER_ADDR,out_bytes);
        noc_wait_writes();
        PHYS_WR32(BH_DONE_BUF_ADDR,seq);
        for (unsigned j=4u;j<16u;j+=4u) PHYS_WR32(BH_DONE_BUF_ADDR+j,0u);
        FENCE_L1();
        noc_write_wide_bulk(host,dma+BH_DMA_DONE_OFFSET,BH_DONE_BUF_ADDR,16u);
        noc_wait_writes();
    }
}
