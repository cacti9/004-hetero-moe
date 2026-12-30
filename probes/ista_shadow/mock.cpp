// Synthetic, no Basalt runtime. Use the pinned stock victim helper, not Preview's room rule.
#include "basalt/core/ista_shadow.hpp"
#include "basalt/core/tier_policy.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <random>
#include <vector>

namespace sh = ista_shadow;
namespace tr = ista_trace;
using Table = std::array<int32_t, sh::experts>;
struct Blob { uint64_t bytes; };
struct Sample {
    Table res, ram;
    uint64_t stamps[sh::experts]{};
    int ids[48]{}, index[48]{}, order[48]{};
    bool reading[48]{};
    int k = 0, vacant = 0;
    uint64_t unit = 6912000;
    std::vector<Blob> blobs;
    Sample() { ram.fill(-1); res.fill(-1); }
    void stock() {
        for (int i = 0; i < k; ++i) {
            const int e = ids[i];
            if (res[e] >= 0 || ram[e] >= 0) {
                for (int j = 0; j < i; ++j) if (reading[j] && ids[j] == e) {
                    reading[i] = true;
                    index[i] = index[j];
                    break;
                }
                continue;
            }
            if (vacant) {
                if (auto* x = sh::row()) ++x->vacancies;
                ram[e] = 500 + --vacant;
            } else {
                const int v = basalt::core::policy::pick_victim(ram.data(), stamps, sh::experts, ids, k);
                if (v < 0) continue;
                sh::evict(v);
                ram[e] = ram[v];
                ram[v] = -1;
            }
            index[i] = int(blobs.size());
            order[index[i]] = e;
            blobs.push_back({unit});
            reading[i] = true;
        }
    }
    bool matches(const sh::Preview& p) const {
        return p.check(ids, res.data(), ram.data(), reading, index, order, blobs, unit);
    }
};

void differential() {
    std::mt19937 rng(94);
    int aliases = 0, mapped = 0, reads = 0;
    for (int trial = 0; trial < 6000; ++trial) {
        Sample s;
        s.k = 1 + rng()%48;
        s.vacant = rng()%4;
        for (int e = 0; e < 40; ++e) {
            if (rng()%5 == 0) s.ram[e] = e;
            if (rng()%4 == 0) s.res[e] = e;
            s.stamps[e] = rng()%3;
        }
        for (int i = 0; i < s.k; ++i) s.ids[i] = rng()%40;
        sh::Preview p;
        assert(p.predict(s.ids,s.k,s.res.data(),s.ram.data(),s.vacant,s.unit));
        s.stock();
        assert(s.matches(p));
        mapped += p.mapped != 0;
        reads += p.n;
        for (int i = 0; i < s.k; ++i) {
            if (s.reading[i]) {
                for (int j = 0; j < i; ++j) if (s.ids[j] == s.ids[i]) ++aliases;
                ++s.index[i]; assert(!s.matches(p)); --s.index[i];
            }
            s.reading[i] = !s.reading[i]; assert(!s.matches(p)); s.reading[i] = !s.reading[i];
            if (p.mapped & sh::bit(i)) { s.ram[s.ids[i]] = 0; assert(!s.matches(p)); s.ram[s.ids[i]] = -1; }
        }
        if (p.n) {
            ++s.order[0]; assert(!s.matches(p)); --s.order[0];
            ++s.blobs[0].bytes; assert(!s.matches(p));
            s.blobs.pop_back(); assert(!s.matches(p));
        }
    }
    assert(aliases && reads && mapped);
    for (int id : {-1,384}) {
        Sample s;
        sh::Preview p;
        assert(!p.predict(&id,1,s.res.data(),s.ram.data(),0,1));
        assert(!p.predict(&id,49,s.res.data(),s.ram.data(),0,1));
    }
    std::printf("6000 comparisons; reads=%d prior alias pairs=%d mapped visits=%d\n", reads, aliases, mapped);
}

struct Lookup {
    int k;
    int experts[48]{};
    bool dev[48]{}, peer[48]{}, dropped[48]{}, fetched[48]{}, reading[48]{};
};
uint64_t bytes(int layer) {
    return layer < 16 ? 6912000 : layer < 20 ? 7188480 : layer < 33 ? 7649280 :
           layer == 33 ? 8017920 : layer == 34 ? 8202240 : layer < 38 ? 8386560 :
           layer == 38 ? 9123840 : 9861120;
}

void fixture(bool inject) {
    for (int w = 0; w < 3; ++w) {
        const int t = w == 0 ? 8 : w == 1 ? 1 : 2;
        {
            tr::Window window(false);
            for (int l = 0; l < 40; ++l) {
                tr::Visit visit(l,t,6,t>1);
                visit.stamp(tr::ids_ready);
                visit.stamp(tr::lookup_begin);
                Sample s;
                s.k = w == 0 ? 48 : 6;
                s.unit = bytes(l);
                for (int i = 0; i < s.k; ++i) {
                    s.ids[i] = i;
                    if (i >= 3) s.res[i] = i;
                }
                if (w < 2) {
                    s.ram[2] = 0;
                    s.ram[100] = 1;
                    if (w == 0) s.vacant = 1;
                    else s.ram[101] = 2;
                } else {
                    s.res[0] = 0;
                    s.ram[1] = 1;
                    s.ids[2] = 100;
                }
                sh::before(true,l,s.ids,s.k,s.res.data(),s.ram.data(),s.vacant,s.unit);
                s.stock();
                if (inject && !l && !w) ++s.blobs[0].bytes;
                sh::after(s.ids,s.res.data(),s.ram.data(),s.reading,s.index,s.order,s.blobs);
                Lookup lk{};
                lk.k = s.k;
                int csr[49]{};
                for (int i = 0; i < s.k; ++i) {
                    const int e = s.ids[i];
                    lk.experts[i] = e;
                    lk.dev[i] = s.res[e] >= 0;
                    lk.reading[i] = s.reading[i];
                    if (!lk.dev[i] && s.ram[e] < 0) tr::note(i,tr::mapped);
                    csr[i+1] = csr[i] + 6*t/s.k;
                }
                for (int i = tr::lookup_end; i <= tr::drained; ++i) visit.stamp(tr::Stamp(i));
                if (s.reading[1]) tr::note(1,tr::first_ready);
                visit.stamp(tr::file_done);
                if (w == 1) {
                    sh::promotion(0,&sh::Extra::uses);
                    sh::promotion(1,&sh::Extra::uses);
                    sh::promotion(0,&sh::Extra::threshold);
                    sh::promotion(0,&sh::Extra::claimed);
                }
                visit.finish(lk,t>1 ? csr : nullptr,true,false,false,true);
            }
        }
        tr::accept(t,0,1,w==2 ? 2 : 1,w==2,w!=1);
    }
}
int main(int argc, char** argv) {
    assert(argc == 2);
    if (!std::strcmp(argv[1],"compare")) { differential(); return 0; }
    const bool multi = !std::strcmp(argv[1],"multi");
    sh::start(multi ? 2 : 1);
    if (multi || !std::strcmp(argv[1],"off")) { assert(!tr::state.data && !sh::extras); return 0; }
    assert(tr::state.data && sh::extras);
    { tr::Window prompt(true); tr::Visit visit(0,1,6,false); assert(!sh::row()); }
    const bool bad = !std::strcmp(argv[1],"bad");
    fixture(bad);
    assert(tr::state.used == 120 && tr::state.rejected == unsigned(bad));
    sh::stop();
}
