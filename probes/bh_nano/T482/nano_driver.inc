// SPDX-License-Identifier: Apache-2.0
// Included after BlackholeDevice::Impl in bh_gsq_device.cpp.
namespace nano {
using bh_gsq::BlackholeDevice;
void load_embedded(BlackholeDevice &);

struct Driver {
    static void init(BlackholeDevice &d) {
        auto &p=*d.impl_;
        if (p.nano_attempted || p.active || d.usable_tiles()!=detail::tiles || d.dram_coords_.size()!=detail::tiles)
            throw std::runtime_error("Nano requires a fresh 120-tile device");
        p.nano_attempted=true;
        load_embedded(d);
        d.check_workers();
        for (unsigned t=0; t<detail::tiles; ++t) {
            const auto coord=d.dram_coords_[t];
            const BhGsqRun runs[]={bh_nano_run(t,0,coord), bh_nano_run(t,1,coord)};
            BhGsqRun back[2];
            d.write_tile_l1(t,BH_EXT_RUN_TABLE_ADDR,runs,sizeof(runs));
            d.read_tile_l1(t,BH_EXT_RUN_TABLE_ADDR,back,sizeof(back));
            if (std::memcmp(back,runs,sizeof(runs))) throw std::runtime_error("Nano run table readback");
        }
        p.nano_ready=true;
    }

    static void dispatch(BlackholeDevice &d, const detail::Packet &packet, const uint16_t *x, float *y) {
        auto &p=*d.impl_;
        if (!p.active || !p.nano_ready || p.fast_seq >= BH_SENTINEL_READY-1)
            throw std::runtime_error("Nano device not ready or sequence exhausted");
        // Leave poisoned on timeout. In particular, never overwrite an in-flight
        // DMA payload by attempting to retry or falling back to MMIO.
        p.nano_ready=false;
        const uint32_t seq=++p.fast_seq;
        const auto read=[&](uint32_t a) {return p.read_l1_u32(0,a);};
        const auto write=[&](uint32_t a, uint32_t v) {p.write_l1_u32(0,a,v);};
        if (p.dma_buf) {
            // Missing DMA lanes must stay nonfinite, not reuse a prior token.
            std::memset(p.dma_buf+BH_DMA_OUT_OFFSET,0xff,packet.output_bytes());
            std::memcpy(p.dma_buf+BH_DMA_CMD_OFFSET,&packet,packet.size());
            std::memcpy(p.dma_buf+BH_DMA_IN_OFFSET,x,packet.input_bytes());
            std::atomic_thread_fence(std::memory_order_release);
            write(BH_HOST_OUT_BYTES_ADDR,packet.output_bytes());
        } else {
            p.write_l1(0,BH_MOE_CMD_ADDR,&packet,packet.size());
            p.write_l1(0,BH_INPUT_ADDR,x,packet.input_bytes());
        }
        if (read(BH_ERROR_ADDR)) throw std::runtime_error("Nano stale firmware error");
        write(BH_CMD_ADDR,BH_CMD_NANO);
        write(BH_ARG0_ADDR,packet.size());
        write(BH_ARG1_ADDR,0u);
        write(BH_GO_ADDR,seq);
        const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(10);
        auto completion=[&] {
            if (p.dma_buf) return *reinterpret_cast<volatile uint32_t*>(p.dma_buf+BH_DMA_DONE_OFFSET);
            return read(BH_SENTINEL_ADDR);
        };
        for (unsigned spins=1; ; ++spins) {
            const bool done=completion()==seq;
            if (done || !p.dma_buf || !(spins & 0xffffu)) {
                const uint32_t err=read(BH_ERROR_ADDR);
                if (err || (!done && std::chrono::steady_clock::now() > deadline)) {
                    throw std::runtime_error("Nano fail/timeout card=" + std::to_string(d.device_id()) +
                        " seq="+std::to_string(seq)+" err=0x"+bh_gsq::hex32(err)+
                        " wp=0x"+bh_gsq::hex32(read(BH_WAYPOINT_ADDR)));
                }
                if (done) break;
            }
        }
        if (p.dma_buf) {
            std::atomic_thread_fence(std::memory_order_acquire);
            if (seq==1 && std::getenv("BH_DIAG")) {
                std::vector<uint8_t> back(packet.input_bytes());
                p.read_l1(0,BH_INPUT_ADDR,back.data(),back.size());
                if (std::memcmp(back.data(),x,back.size())) throw std::runtime_error("Nano DMA input mismatch");
            }
            std::memcpy(y,p.dma_buf+BH_DMA_OUT_OFFSET,packet.output_bytes());
        } else {
            p.read_l1(0,BH_GATHER_ADDR,y,packet.output_bytes());
        }
        p.nano_ready=true;
    }
};

void init(BlackholeDevice &d) { Driver::init(d); }
void run(BlackholeDevice &d, unsigned ordinal, unsigned rows, const uint16_t *x_bf16,
         const int32_t *expert_ids, const float *weights, float *y) {
    detail::execute(d.device_id(), ordinal, rows, x_bf16, expert_ids, weights, y,
        [&](const detail::Packet &packet, const uint16_t *x, float *out) {Driver::dispatch(d,packet,x,out);});
}
} // namespace nano
