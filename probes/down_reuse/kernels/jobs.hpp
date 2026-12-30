#pragma once
#include "../../expert_bfp8/kernels/protocol.hpp"

namespace down_reuse {
constexpr unsigned kt = 72, nt = 160, workers = 110;
struct Jobs {
    unsigned first, count;
    constexpr unsigned page(unsigned j) const { return first + workers*j; }
};
constexpr Jobs plan(bool reuse, unsigned wave, unsigned core) {
    return {wave*workers + core, reuse && core < nt-workers ? 2u : 1u};
}

template<class R> inline void read_jobs(R& r, Jobs jobs) {
    for (unsigned i=0; i<jobs.count; ++i)
        gate_overlap::produce<2>(r,kt,nt,jobs.page(i));
}
template<class C> inline void compute_jobs(C& c, unsigned count) {
    for (unsigned i=0; i<count; ++i) {
        c.acquire_clear();
        gate_overlap::consume<2,kt>(c);
        c.commit_pack_release();
    }
}
template<class W> inline void write_jobs(W& w, Jobs jobs) {
    for (unsigned i=0; i<jobs.count; ++i) w.store(jobs.page(i));
}
} // namespace down_reuse
