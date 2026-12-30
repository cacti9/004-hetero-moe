// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "../T481/bh/src/bh_gsq_abi.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <stdexcept>

namespace nano::detail {
constexpr unsigned width = 768, routes = 10, experts = 512, tiles = 120;
constexpr uint64_t pool_end = BH_NANO_BASE + uint64_t(BH_NANO_SLOT_BYTES)*BH_NANO_SLOTS;
static_assert(BH_NANO_SLOT_BYTES == 442368 && BH_NANO_BASE == (512u<<20));
static_assert(BH_NANO_SLOTS == 14*experts && pool_end < BH_DRAM_CHANNEL_BYTES);
static_assert(BH_NANO_MAX_TOKENS == 8 && BH_NANO_MAX_EXPERTS == 8*routes);
static_assert(BH_DRAM_CHANNELS == 8 && tiles <= BH_MAX_TILES);
static_assert(BH_CMD_NANO > 12 && std::endian::native == std::endian::little);

inline void check_upload(unsigned ch, uint64_t offset, const void *src, size_t n) {
    if (!src || !n || ch >= BH_DRAM_CHANNELS || offset < BH_NANO_BASE || offset >= pool_end ||
        n > pool_end-offset || (offset-BH_NANO_BASE)%BH_NANO_SLOT_BYTES || n%BH_NANO_SLOT_BYTES)
        throw std::invalid_argument("Nano bank write outside slot layout");
}

struct Packet {
    BhMoeLayerHeader header;
    BhMoeExpertEntry entries[BH_NANO_MAX_EXPERTS];
    uint32_t size() const { return sizeof(header) + header.num_experts * sizeof(entries[0]); }
    uint32_t input_bytes() const { return header.num_tokens * width * sizeof(uint16_t); }
    uint32_t output_bytes() const { return header.num_tokens * width * sizeof(float); }
};
static_assert(offsetof(Packet, entries) == 32 && sizeof(Packet) == 7712);
static_assert(sizeof(Packet) <= BH_MOE_CMD_BYTES && BH_DMA_CMD_OFFSET+sizeof(Packet) <= BH_DMA_TOTAL_BYTES);
static_assert(BH_DMA_IN_OFFSET + 8*width*2 <= BH_DMA_OUT_OFFSET && 8*width*2 <= BH_INPUT_BYTES);
static_assert(BH_DMA_OUT_OFFSET + 8*width*4 <= BH_DMA_DONE_OFFSET && 8*width*4 <= BH_MOE_GATHER_MAX_BYTES);
static_assert(BH_DMA_DONE_OFFSET+64 <= BH_DMA_CMD_OFFSET);

// Validate the entire call before ringing even one doorbell. A packet is a
// disjoint row window: all ten routes of each row fit, so host accumulation
// (and any rounding from partial sums) is unnecessary.
template<class Submit>
void execute(unsigned card, unsigned ordinal, unsigned rows, const uint16_t *x,
             const int32_t *ids, const float *weights, float *y, Submit submit) {
    if (ordinal >= 28 || card != (ordinal & 1u) || rows == 0 || rows > 32 || !x || !ids || !weights || !y)
        throw std::invalid_argument("Nano invalid card, ordinal, shape or buffer");
    for (unsigned r=0; r<rows; ++r) {
        bool padding = false;
        for (unsigned j=0; j<routes; ++j) {
            const auto pos = r*routes+j;
            const int32_t e = ids[pos];
            const auto bits = std::bit_cast<uint32_t>(weights[pos]) & 0x7fffffff;
            if (e == -1 && !bits && j) { padding=true; continue; }
            if (padding || uint32_t(e) >= experts || bits >= 0x7f800000)
                throw std::invalid_argument("Nano invalid route");
            for (unsigned i=0; i<j; ++i)
                if (ids[r*routes+i] == e) throw std::invalid_argument("Nano duplicate expert");
        }
    }
    for (unsigned first=0; first<rows; first+=BH_NANO_MAX_TOKENS) {
        const unsigned n = std::min(rows-first, BH_NANO_MAX_TOKENS);
        Packet packet;
        packet.header = {n,0,width,width,0,0,0,0};
        // Entry indices plus one, in stable order of first appearance.
        std::array<uint8_t,experts> index{};
        for (unsigned i=0; i<n; ++i) {
            for (unsigned j=0; j<routes; ++j) {
                const unsigned pos=(first+i)*routes+j;
                const int32_t e=ids[pos];
                if (e == -1) break;
                if (!index[e]) {
                    auto &entry = packet.entries[packet.header.num_experts++];
                    index[e]=packet.header.num_experts;
                    entry={};
                    entry.run_dn=1;
                    const uint32_t slot=(ordinal/2)*experts+e;
                    entry.dram_delta_gu=entry.dram_delta_dn=slot*BH_NANO_SLOT_BYTES;
                }
                auto &entry=packet.entries[index[e]-1];
                const unsigned b=entry.n_tok++;
                entry.tok_idx[b]=i;
                entry.weight[b]=weights[pos];
            }
        }
        submit(packet, x+first*width, y+first*width);
    }
}
} // namespace nano::detail
