// T181: test cap boundaries and ordinary v5 allocation requests, no hardware.
#include "sizing.inc"
#include <iomanip>

int main() {
    using namespace basalt::core;
    Layout model;
    auto& s = model.sizing;
    constexpr uint64_t target = 79*GiB/16;
    std::array<uint64_t,384> spans{};
    std::cout << "N bytes homes file raw padded min_usable\n";
    for (auto [h,n] : std::vector<std::pair<int,const char*>>{
            {204,"57.00"},{205,"57.25"},{206,"57.50"},{222,"62.00"},{223,"62.25"}}) {
        auto floor = threshold(s,h);
        // Same binary64 conversion as cli/arguments.cpp:282-287, valid constants only.
        auto cap = static_cast<uint64_t>(std::strtod(n,nullptr)*1073741824.0);
        assert(cap/each == uint64_t(h));
        s.s_.resident_budget = h*each-1;
        assert(s.run(80*GiB).homes.ram == h-1);
        s.s_.resident_budget++;
        assert(s.run(80*GiB).homes.ram == h);
        s.s_.resident_budget = cap;
        assert(s.run(floor-1).homes.ram == h-1);
        for (uint64_t usable : {floor,80*GiB,100*GiB}) {
            auto a = s.run(usable);
            assert(a.homes.main == 31 && a.homes.peer == 0 && a.homes.ram == h && a.homes.file == 353-h);
            assert(a.ram_cap == -1 && a.estimate == (h+1)*each);
            if (usable == floor) assert(a.keep == 4*GiB);
            if (usable == 100*GiB) assert(a.keep < 4*GiB);
        }
        s.s_.resident_budget = 0;
        ExpertTier stock(h,vector<int>(40),model.sizes);
        LoadPlan plan;
        std::string err;
        assert(stock.load_ram(plan,err) && stock.cover_ == h && stock.ram_bytes() == (h+1)*each);
        for (int l=0; l<40; ++l) {
            auto raw = model.sizes[l]*(h+1);
            assert(stock.spare_[l] == h && stock.ram_allocations_[l].requested == raw);
            spans[h] += rounded(raw);
        }
        assert(stock.padded_total == spans[h]);
        std::cout << n << ' ' << cap << ' ' << h << ' ' << 353-h << ' ' << stock.ram_bytes()
                  << ' ' << spans[h] << ' ' << floor << '\n';
    }
    std::cout << "base cut saved_GiB error_MiB\n" << std::fixed << std::setprecision(7);
    for (int base : {222,223}) {
        for (int h : {base-18,base-17}) {
            auto delta = spans[base]-spans[h];
            assert((h==base-18 && delta>target) || (h==base-17 && delta<target));
            std::cout << base << ' ' << h << ' ' << double(delta)/GiB << ' '
                      << (int64_t(delta)-int64_t(target))/(1<<20) << '\n';
        }
    }
}
