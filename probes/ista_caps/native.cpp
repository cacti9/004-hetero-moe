// Host-only harness around pinned Basalt fragments. No engine or CUDA headers.
#include "caps.hpp"
#include <cassert>
#include <cstdio>
#include <memory>
#include <string>

namespace basalt::core {
using std::vector;
struct ExpertTierSpec {
    struct Layer { uint64_t blob_bytes; };
    vector<Layer> layers;
    std::string name = "fixture";
    int fd = -1;
};
struct LoadItem {
    using Completion = std::shared_ptr<int>;
    Completion ready;
    int file = -1, device = -1;
    uint64_t off = 0, bytes = 0;
    uint8_t *host = nullptr, *dev = nullptr;
};
struct LoadPlan {
    vector<LoadItem> jobs;
    int file_fd(int f) { return f; }
    void add(const LoadItem& item) { jobs.push_back(item); }
};
struct Recorder {
    bool dry = true, fail = false;
    int drift = 0;
    uint64_t requested = 0;
    vector<uint8_t> bytes;
    bool allocate(uint64_t n, bool, bool, bool, const vector<int>*) {
        requested = n;
        if (!dry) {
            if (n > 65536) return false;
            bytes.assign(n, 0xa5); // raw, not page-padded; leave spare untouched
        }
        return !fail;
    }
    uint8_t* data() { return bytes.data(); }
    uint64_t capacity() const { return ram_padded(requested) + drift; }
};

struct ExpertTier {
    const Caps caps;
    const bool metadata_only;
    const int n_expert_ = Caps::experts, n_layers_;
    ExpertTierSpec s_;
    policy::Homes homes_;
    int cover_ = 0;
    bool lead_on_ = false;
    uint64_t padded_total = 0;
    vector<int> base_lo_, base_cap_, res_, owner_, spare_, ram_idx_, fallback, rank;
    vector<bool> fixed_tt, ram_compact_;
    vector<uint64_t> ram_compact_span_, ram_compact_off_, offsets;
    vector<Recorder> ram_allocations_;
    vector<uint8_t*> ram_;
    vector<uint8_t> main_tags;
    ExpertTier(int base, const vector<int>& tt, const vector<uint64_t>& blobs, bool dry = true)
      : caps(base, tt, blobs), metadata_only(dry), n_layers_(tt.size()),
        homes_(policy::plan_homes(n_expert_, Caps::main, 0, base, -1)),
        res_(n_layers_ * n_expert_, -1), owner_(n_layers_ * Caps::main, -1),
        ram_allocations_(n_layers_), main_tags(owner_.size()) {
        uint64_t off = 0;
        for (int l = 0; l < n_layers_; ++l) {
            ram_allocations_[l].dry = dry;
            s_.layers.push_back({blobs[l]});
            offsets.push_back(off);
            if (!dry) off += blobs[l]*n_expert_;
            base_lo_.push_back(l * Caps::main);
            for (int r = 0; r < n_expert_; ++r) rank.push_back((17*r + l) % n_expert_);
        }
    }
    int ranked(int l, int r) const { return rank[l*n_expert_ + r]; }
    int base_n(int) const { return Caps::main; }
    bool has_per_expert(int) const { return false; }
    uint64_t blob_bytes_at(int l, int) const { return s_.layers[l].blob_bytes; }
    uint64_t blob_off_at(int l, int e) const { return offsets[l] + e*blob_bytes_at(l,e); }
    const uint8_t* slot_ptr(int slot) const { return &main_tags.at(slot); }
    uint8_t* ram_ptr(int, int) const;
    bool load_ram(LoadPlan&, std::string&);
    bool load_filtered(LoadPlan&, std::string&);
    bool load_capped(LoadPlan&, std::string&);
    uint64_t ram_bytes() const;
    uint64_t capped_bytes() const;
};

#include "helpers.inc"
#include "stock.inc"
#include "filtered.inc"
#include "capped.inc"

constexpr uint64_t blob = 6912000;
uint64_t padded(uint64_t bytes) { return ((bytes - 1) / 2097152 + 1) * 2097152; }

void full(int base, int k, int count) {
    vector<int> tt(40);
    std::fill_n(tt.begin(), count, k);
    vector<uint64_t> layout(40, blob);
    ExpertTier stock(base,tt,layout), filter(base,tt,layout), trial(base,tt,layout);
    LoadPlan jobs;
    std::string err;
    assert(stock.load_ram(jobs,err) && filter.load_filtered(jobs,err) && trial.load_capped(jobs,err));
    assert(stock.ram_bytes() == 40*(base+1)*blob && filter.ram_bytes() == stock.ram_bytes());
    assert(stock.padded_total == 40*padded((base+1)*blob) && stock.padded_total == filter.padded_total);
    uint64_t raw = 0, total = 0;
    vector<int> slots;
    for (int l = 0; l < 40; ++l) {
        int cap = tt[l] ? 353-k : base;
        slots.push_back(cap);
        uint64_t bytes = (cap+1)*blob;
        assert(stock.ram_allocations_[l].requested == (base+1)*blob);
        assert(filter.ram_allocations_[l].requested == (base+1)*blob);
        assert(trial.ram_allocations_[l].requested == bytes);
        assert(trial.ram_allocations_[l].bytes.empty());
        assert(trial.fallback[l] == (tt[l] ? cap : -1));
        assert(trial.spare_[l] == (tt[l] ? -1 : cap));
        raw += bytes;
        total += padded(bytes);
    }
    assert(trial.ram_idx_ == filter.ram_idx_ && trial.res_ == stock.res_);
    assert(trial.capped_bytes() == raw && trial.padded_total == total);
    assert(trial.caps.relief() == stock.padded_total-total);
    assert(trial.caps.permits(slots,0) && !trial.caps.permits(slots,1));
    if (count == 6 && k == 353 && base == 222) {
        assert(trial.caps.relief() == 9198108672ULL);
        std::fill(slots.begin()+6,slots.end(),257);
        assert(6*padded(blob) + 34*padded(258*blob) < stock.padded_total);
        assert(!trial.caps.permits(slots,0));
    }
    std::printf("base=%d %d x %d: stock=filter %llu capped %llu saved %llu raw_saved %llu\n",
                base,count,k,(unsigned long long)stock.padded_total,(unsigned long long)total,
                (unsigned long long)trial.caps.relief(),(unsigned long long)(stock.ram_bytes()-raw));
}

void mixed() {
    vector<int> tt{353,353,353,151,285,0};
    vector<uint64_t> sizes{2097151,2097152,2097153,blob,4097,65535};
    vector<int> places{0,0,0,202,68,222};
    ExpertTier tier(222,tt,sizes);
    LoadPlan plan;
    std::string err;
    assert(tier.load_capped(plan,err));
    uint64_t sum = 0;
    for (size_t l = 0; l < tt.size(); ++l) {
        auto raw = (places[l]+1)*sizes[l];
        assert(tier.ram_allocations_[l].requested == raw);
        sum += padded(raw);
    }
    assert(sum == tier.padded_total && tier.caps.permits(places,0));
    std::printf("mixed: padded %llu\n",(unsigned long long)sum);
}

void sinks(const vector<int>& tt, const vector<uint64_t>& sizes) {
    ExpertTier tier(222,tt,sizes,false);
    LoadPlan p;
    std::string err;
    assert(tier.load_capped(p,err));
    size_t j = 0;
    uint64_t total = 0;
    for (int l = 0; l < tier.n_layers_; ++l) {
        int cap = tt[l] ? 353-tt[l] : 222;
        vector<int> inverse(384);
        for (int r = 0; r < 384; ++r) inverse[tier.ranked(l,r)] = r;
        auto& mem = tier.ram_allocations_[l].bytes;
        assert(mem.size() == (cap+1)*sizes[l]);
        total += mem.size();
        int held = 0;
        for (int e = 0; e < 384; ++e) {
            int r = inverse[e], idx = l*384+e;
            bool main = r < 31, ram = !main && r < 31+cap;
            assert(tier.fixed_tt[idx] == (tt[l] && !main && !ram));
            assert(tier.ram_idx_[idx] == (ram ? held : -1));
            assert(tier.res_[idx] == (main ? l*31+r : -1));
            if (!main && !ram) continue;
            auto& job = p.jobs.at(j++);
            assert(job.off == tier.offsets[l]+e*sizes[l] && job.bytes == sizes[l]);
            if (main) {
                assert(!job.host && job.dev == tier.slot_ptr(l*31+r));
            } else {
                assert(!job.dev && job.host == mem.data()+held*sizes[l]);
                std::fill_n(job.host,job.bytes,0x42);
                ++held;
            }
        }
        assert(held == cap);
        for (size_t i = 0; i < mem.size(); ++i) assert(mem[i] == (i < cap*sizes[l] ? 0x42 : 0xa5));
    }
    assert(j == p.jobs.size() && total == tier.capped_bytes());
    std::printf("small: %zu sinks, %llu real raw bytes; guard intact\n",j,(unsigned long long)total);
}

void negative() {
    auto invalid = [](int base, vector<int> tt, vector<uint64_t> layout) {
        try { Caps c(base,tt,layout); } catch (const std::invalid_argument&) { return; }
        assert(false);
    };
    for (int k : {-1,130,354}) invalid(222,{k},{blob});
    invalid(354,{353},{blob});
    invalid(222,{151,353},{blob});
    invalid(222,{353},{0});
    invalid(222,{353},{UINT64_MAX});
    invalid(222,{353},{UINT64_MAX/223});  // padding overflow
    invalid(222,{353,353},{UINT64_MAX/300,UINT64_MAX/300});
    for (int fault = 0; fault < 9; ++fault) {
        ExpertTier tier(222,{353,151,0},{17,29,41},false);
        switch (fault) {
            case 0: tier.homes_.ram++; break;
            case 1: tier.s_.layers[2].blob_bytes++; break;
            case 2: tier.rank[0] = tier.rank[1]; break;
            case 3: tier.rank[0] = 384; break;
            case 4: tier.ram_allocations_[1].drift = 1; break;
            case 5: tier.ram_allocations_[1].drift = -1; break;
            case 6: tier.ram_allocations_[1].fail = true; break;
            case 7: tier.lead_on_ = true; break;
            case 8: tier.homes_.peer++; break;
        }
        LoadPlan p;
        std::string err;
        assert(!tier.load_capped(p,err) && p.jobs.empty());
    }
    Caps tiny(222,{353,151,0},{17,29,41});
    assert(tiny.relief() == 0 && !tiny.permits({1,202,222},0));
    assert(!tiny.permits({202,0,222},0));
    std::puts("negative controls passed");
}
} // namespace basalt::core

int main() {
    using namespace basalt::core;
    for (int k : {0,131,151,227,285,353}) full(222,k,6);
    full(223,130,6);
    full(223,353,6);
    full(222,353,40); // cover_ == 0: every spare still allocated
    mixed();
    sinks({353,151,0,285},{17,29,41,53});
    sinks({353,353},{13,19});
    negative();
}
