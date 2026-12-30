// Differential probe for one pinned v5, non-unified, no-peer sizing path.
#include "allocator.inc"
#include <fstream>
#include <numeric>
#include <iostream>
#include <array>

namespace basalt::core {
#include "policy.inc"
constexpr uint64_t GiB = 1ull << 30;
constexpr uint64_t card = 34178731008ull - (256+1024+600)*(1ull<<20);
constexpr uint64_t each = 299151360;
constexpr uint64_t reserve = 8*GiB;
struct Reading { uint64_t available, pinnable; };
namespace platform {
uint64_t effective_ram_reserve(Reading, uint64_t r, bool) { return r; }
}
struct Reads { uint64_t planned_ram_bytes; };
struct RamAllocation {
    bool committed;
    uint64_t size;
    bool allocation_pinned() const { return committed; }
    uint64_t capacity() const { return size; }
};
uint64_t remaining(uint64_t prior, uint64_t est_ram_bytes, const vector<RamAllocation>& ram_allocations_) {
    Reads reads{prior + est_ram_bytes};
#include "deduct.inc"
    return reads.planned_ram_bytes;
}

struct Account {
    policy::Homes homes;
    uint64_t estimate, floor, keep, planned, unit;
    int ram_cap;
};
struct Sizing {
    struct Spec : ExpertTierSpec {
        uint64_t resident_budget = 0;
        int diag_tier_ram = -1, profile_layers = 40;
        bool keep_homes = false;
    } s_;
    int n_layers_ = 40, n_expert_ = 384;
    bool has_per_expert(int) { return false; }
    uint64_t layer_bytes(int l) { return s_.layers.at(l).blob_bytes*n_expert_; }
    int ranked(int,int) { std::abort(); }
    uint64_t blob_bytes_at(int,int) { std::abort(); }
    uint64_t main_homes_bytes(int) { std::abort(); }
    uint64_t homes_room(int) { return 0; }
    uint64_t ram_avail_for(uint64_t avail, int) { return avail; }
    Account run(uint64_t usable, uint64_t prior = 0, uint64_t unpinnable = 0,
                uint64_t whole_room = 100*GiB, const Caps* freeze = nullptr) {
        int main_homes = 31, peer_slots = 0;
        bool unified = false;
        uint64_t ram_reserve = reserve, usable_phys = usable;
        Reading hm{usable + unpinnable, usable};
        policy::Homes homes_;
        Reads reads{prior};
#include "planner.inc"
        // Probe-only proposal between native lines 443 and 444: substitute
        // padded cost and protect the old padded envelope, or fail closed.
        if (freeze) {
            if (!freeze->matches(homes_,s_.layers) ||
                freeze->total()+freeze->relief() > ram_tier_room(usable,plan_extra+tier_extra,true))
                throw std::invalid_argument("replan or insufficient envelope");
            est_ram_bytes = freeze->total();
        }
#include "charge.inc"
        assert(one_each == one_each_ram && max_blob == 9861120);
        assert(planned_before == prior);
        return {homes_,est_ram_bytes,ram_floor,tier_extra,reads.planned_ram_bytes,one_each_ram,ram_cap};
    }
};

using Pair = std::array<uint64_t,2>;
struct Layout {
    Sizing sizing;
    vector<uint64_t> sizes;
    vector<int> iq, anchors{0,4,14,21,31,36};
    Layout() {
        std::ifstream f("layout.txt");
        std::string header;
        std::getline(f,header);
        uint64_t next = 0;
        for (int l=0; l<40; ++l) {
            int layer,g,d;
            uint64_t offset,bytes;
            assert(f >> layer >> g >> d >> offset >> bytes);
            assert(layer == l && next == offset && bytes%256 == 0);
            next += 384*bytes;
            sizing.s_.layers.push_back({bytes});
            sizes.push_back(bytes);
            if (g == 19 && d == 19) {
                assert(bytes == 6912000);
                iq.push_back(l);
            }
        }
        assert(next == 114874122240ULL && next == 384*each);
        assert(iq.size() == 16 && iq[8] == 19 && iq[9] == 21);
        for (int l:anchors) assert(std::binary_search(iq.begin(),iq.end(),l));
    }
};

// Invert the sizing rule locally, not the machine's actual launch readings.
uint64_t threshold(Sizing& s, int base) {
    uint64_t lo = 60*GiB, hi = 80*GiB;
    while (lo < hi) {
        auto mid = (lo+hi)/2;
        if (s.run(mid).homes.ram >= base) hi=mid; else lo=mid+1;
    }
    assert(s.run(lo-1).homes.ram == base-1 && s.run(lo).homes.ram == base);
    return lo;
}
uint64_t rounded(uint64_t raw) { return ((raw-1)/2097152+1)*2097152; }

void budget_checks(Sizing& s, int base, uint64_t old_padded) {
    auto low = threshold(s,base), high = threshold(s,base+1);
    auto a = s.run(low,123);
    assert(a.homes.main == 31 && a.homes.peer == 0 && a.homes.file == 353-base);
    assert(a.keep == 4*GiB && a.unit == each && a.estimate == (base+1)*each);
    assert(a.floor == 14*GiB + a.estimate/36 && a.planned == 123+a.estimate);
    assert(low == 6*GiB + a.estimate + (a.estimate+35)/36);
    assert(ram_tier_room(low,6*GiB,true) == a.estimate && old_padded > a.estimate);
    assert(ram_tier_room(high-1,6*GiB,true) >= old_padded);
    assert(s.run(low,0,0,0).homes.ram == base && s.run(low,0,0,0).ram_cap == 0);
    assert(s.run(low,0,GiB).keep == 3*GiB && s.run(low,0,GiB).homes.ram > base);
    s.s_.resident_budget = base*each-1;
    assert(s.run(low).homes.ram == base-1);
    s.s_.resident_budget++;
    assert(s.run(high).homes.ram == base);
    s.s_.resident_budget = 0;
    std::cout << "base " << base << " usable [" << low << ',' << high << ") raw " << a.estimate
              << " padded " << old_padded << " floor " << a.floor << " machine_cap " << a.ram_cap << '\n';
}

struct Placement {
    vector<int> tt = vector<int>(40);
    Pair use{};
    bool fits() const { return std::max(use[0],use[1]) <= card; }
    Placement(const vector<int>& layers, int k, uint64_t size, bool balance=false) {
        for (int l:layers) {
            int side = (l>=20 || (balance && l==19));
            assert(!tt[l] && k>0 && k<=353);
            tt[l]=k;
            use[side]+=k*size;
        }
    }
};

// Keep proposed later-tier charges OUTSIDE the frozen displacement. If a
// reported capacity drifts, fail the T135 gate rather than taking credit.
void compare(const Layout& layout, int base, const char* tag, const Placement& p) {
    assert(p.fits());
    ExpertTier stock(base,p.tt,layout.sizes), filter(base,p.tt,layout.sizes), trial(base,p.tt,layout.sizes);
    LoadPlan plan;
    std::string err;
    assert(stock.load_ram(plan,err) && filter.load_filtered(plan,err) && trial.load_capped(plan,err));
    assert(stock.ram_bytes() == (base+1)*each && filter.ram_bytes() == stock.ram_bytes());
    assert(stock.padded_total == filter.padded_total && trial.ram_idx_ == filter.ram_idx_);
    uint64_t raw=0, padded=0, old=0;
    vector<int> slots;
    vector<RamAllocation> alloc;
    for (int l=0; l<40; ++l) {
        int c = p.tt[l] ? 353-p.tt[l] : base;
        slots.push_back(c);
        auto bytes=layout.sizes[l]*(c+1);
        assert(trial.ram_allocations_[l].requested == bytes);
        assert(trial.spare_[l] == (p.tt[l] ? -1 : c));
        assert(trial.fallback[l] == (p.tt[l] ? c : -1));
        alloc.push_back({false,rounded(bytes)});
        raw+=bytes;
        padded+=rounded(bytes);
        old+=rounded(layout.sizes[l]*(base+1));
    }
    assert(trial.capped_bytes()==raw && padded==trial.padded_total && old==stock.padded_total);
    assert(old-padded==trial.caps.relief());
    auto planner = layout.sizing;
    const auto low = threshold(planner,base), high = threshold(planner,base+1);
    auto offer = [&](uint64_t room) { return planner.run(room,123,0,100*GiB,&trial.caps); };
    for (auto denied:{low,high}) {
        try { offer(denied); assert(false); }
        catch (const std::invalid_argument&) {}
    }
    auto amended = offer(high-1);
    assert(amended.planned == padded+123 && amended.floor == 14*GiB+padded/36);
    assert(trial.caps.permits(slots,0) && !trial.caps.permits(slots,1));
    auto growth = [&](int n) {
        uint64_t charge=0;
        auto v=slots;
        for (int l=0; l<40; ++l) {
            if (!p.tt[l]) v[l]+=n;
            charge+=rounded((v[l]+1)*layout.sizes[l]);
        }
        assert(!trial.caps.permits(v,0));
        return charge;
    };
    int grow=0;
    while (base+grow<353 && growth(grow+1)<=old) ++grow;
    // Native deduction against raw vs charging padded; prior tier never consumed.
    for (int mode:{0,1,2}) {
        uint64_t paid=0;
        for (size_t i=0;i<alloc.size();++i) {
            alloc[i].committed = mode==2 || (mode==1 && i%2==0);
            if (alloc[i].committed) paid+=alloc[i].size;
        }
        assert(remaining(123,raw,alloc)==123+raw-std::min(paid,raw));
        assert(remaining(123,padded,alloc)+paid+trial.caps.relief()==123+old);
    }
    std::cout << tag << ' ' << base << ' ' << p.use[0] << ' ' << p.use[1] << ' ' << raw << ' '
              << padded << ' ' << old-padded << ' ' << pin_tracking_bytes(padded) << ' ' << grow << '\n';
}

void run() {
    Layout x;
    constexpr uint64_t bf16=70778880, b8=37601280, mix=25804800, compact=11888640, expanded=19906560;
    vector<int> two{0,21}, four{0,4,21,31};
    assert(card == 32207408128ULL);
    assert(!Placement(x.anchors,152,bf16).fits() && !Placement(four,228,bf16).fits());
    assert(!Placement(x.anchors,286,b8).fits());
    assert(!Placement(x.iq,302,compact).fits() && !Placement(x.iq,338,compact).fits());
    assert(!Placement(x.iq,339,compact,true).fits());
    assert(!Placement(x.iq,180,expanded).fits() && !Placement(x.iq,203,expanded,true).fits());
    assert(!Placement(x.iq,131,b8,true).fits());
    for (int base:{213,217,222,223}) {
        ExpertTier control(base,vector<int>(40),x.sizes);
        budget_checks(x.sizing,base,control.caps.total());
        if (base==213) assert(control.caps.total()==64063799296ULL);
        try { Caps bad(base,vector<int>(40,352-base),x.sizes); assert(false); }
        catch (const std::invalid_argument&) {}
        compare(x,base,"six-BF16-151",{x.anchors,151,bf16});
        compare(x,base,"four-BF16-227",{four,227,bf16});
        compare(x,base,"two-BF16-353",{two,353,bf16});
        compare(x,base,"six-888-285",{x.anchors,285,b8});
        compare(x,base,"six-844-353",{x.anchors,353,mix});
        compare(x,base,"six-888-200",{x.anchors,200,b8});
        compare(x,base,"iq-C-180",{x.iq,180,compact});
        compare(x,base,"iq-C-200",{x.iq,200,compact});
        compare(x,base,"iq-C-301",{x.iq,301,compact});
        compare(x,base,"iq-C8-338",{x.iq,338,compact,true});
        compare(x,base,"iq-E-179",{x.iq,179,expanded});
        compare(x,base,"iq-E8-200",{x.iq,200,expanded,true});
    }
}
} // namespace basalt::core
int main() { basalt::core::run(); }
