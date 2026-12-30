#pragma once
#include "../../down_reuse/kernels/jobs.hpp"

namespace down_handoff {
template<class C> inline void run(C& c, unsigned count) {
    down_reuse::compute_jobs(c,count);
    // SyncHalf: visit both halves, starting with the next free one. Empty
    // sections still commit, wait, and release; never pack or publish a tile.
    for (unsigned i=0; i<2; ++i) {
        c.acquire_clear();
        c.commit_wait();
        c.release();
    }
}
} // namespace down_handoff
