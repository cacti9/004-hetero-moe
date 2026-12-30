#pragma once
#include "basalt/core/tier_policy.hpp"
#include <limits>
#include <stdexcept>

namespace basalt::core {
uint64_t ram_padded(uint64_t);

// Ordinary single-main, no peers, constant bytes within each layer. Freeze
// independently of later planner room or allocation results.
class Caps {
    struct Row { uint64_t blob, span; int cap, tt; };
    std::vector<Row> rows;
    int baseline;
    uint64_t old = 0, target = 0;

    static uint64_t checked_span(int count, uint64_t blob) {
        constexpr uint64_t max = std::numeric_limits<uint64_t>::max();
        // Leave room for the addition inside the pinned ram_padded().
        if (!blob || blob > (max - ((2ULL << 20) - 1)) / (count + 1))
            throw std::invalid_argument("bad slab");
        return blob * (count + 1);
    }
public:
    static constexpr int experts = 384, main = 31, tail = experts - main;
    Caps(int base, const std::vector<int>& tt, const std::vector<uint64_t>& blobs)
        : baseline(base) {
        if (base <= 0 || base > tail || tt.empty() || tt.size() > 40 || tt.size() != blobs.size())
            throw std::invalid_argument("invalid shape");
        for (size_t l = 0; l < blobs.size(); ++l) {
            int k = tt[l];
            if (k && (k < tail - base || k > tail))
                throw std::invalid_argument("exclusive plan needs extra slots or steals main");
            int cap = k ? tail - k : base;
            auto full = ram_padded(checked_span(base, blobs[l]));
            if (old > UINT64_MAX - full) throw std::invalid_argument("aggregate overflow");
            old += full;
            rows.push_back({blobs[l], checked_span(cap, blobs[l]), cap, k});
            target += ram_padded(rows.back().span);  // bounded by old
        }
    }
    int cap(int l) const { return rows.at(l).cap; }
    bool fixed(int l) const { return rows.at(l).tt != 0; }
    bool tt(int l, int rank) const { return rank >= experts - rows.at(l).tt; }
    uint64_t span(int l) const { return rows.at(l).span; }
    uint64_t total() const { return target; }
    uint64_t relief() const { return old - target; }

    template<class Layers>
    bool matches(policy::Homes h, const Layers& layers) const {
        if (h.ram != baseline || h.main != main || h.peer || h.file != tail - baseline ||
            layers.size() != rows.size()) return false;
        for (size_t l = 0; l < layers.size(); ++l)
            if (layers[l].blob_bytes != rows[l].blob) return false;
        return true;
    }
    // Replan gate. Padded bytes alone miss slot growth within one huge page.
    bool permits(const std::vector<int>& proposed, uint64_t later_charge) const {
        if (proposed.size() != rows.size()) return false;
        uint64_t available = old - relief();
        for (size_t l = 0; l < rows.size(); ++l) {
            if (proposed[l] != rows[l].cap) return false;
            auto cost = ram_padded(checked_span(proposed[l], rows[l].blob));
            if (cost > available) return false;
            available -= cost;
        }
        return later_charge <= available;
    }
};
} // namespace basalt::core
