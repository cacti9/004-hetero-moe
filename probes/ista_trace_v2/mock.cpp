// Host-only schema fixture. Every route, tier, timestamp and acceptance sequence is synthetic.
#include "ista_trace.hpp"
#include <algorithm>
#include <cassert>
#include <cstring>

struct Lookup {
    int k = 6, experts[48]{};
    bool dev[48]{}, peer[48]{}, reading[48]{}, dropped[48]{}, fetched[48]{};
};

static void verify(int t) {
    using namespace ista_trace;
    Window w(false);
    for (int il = 0; il < layers; ++il) {
        Visit v(il, t, 6, t > 1);
        assert(v.r);
        Lookup lk;
        int offsets[49]{};
        if (il == 3) lk.k = 6*t;
        for (int i = 0; i < lk.k; ++i) {
            lk.experts[i] = 383 - i;
            offsets[i+1] = offsets[i] + (il == 3 ? 1 : t);
        }
        if (il == 1 || il == 2) {
            for (int i = 0; i < 6; ++i) lk.dev[i] = true;
            if (il == 2) { lk.dev[0] = false; lk.peer[0] = true; }
        } else if (il == 0) {
            lk.dev[0] = lk.peer[1] = true;
            lk.reading[2] = lk.reading[3] = true;
            note(2, first_ready);
            note(4, mapped);
        } else if (il == 3) {
            lk.dev[0] = lk.peer[1] = lk.fetched[0] = lk.fetched[1] = true;
        }
        for (int j = ids_ready; j <= file_done; ++j) v.stamp((Stamp) j);
        v.finish(lk, t == 1 ? nullptr : offsets, il != 1 && il != 2, il == 2, il == 2, true);
    }
}

// A pair with T070's aggregate counter constraints. Artificial order and accepted lengths.
static void pair() {
    using namespace ista_trace;
    const int widths[][8] = {{4,141,208,195,242,363,43,62}, {1,315,306,386,127,284,17,39}};
    for (int run = 0; run < 2; ++run) {
        int ordinal = 0, sent0 = 1, budget = run == 0 ? 3868 - 7 : 3644;
        for (int t = 1; t <= 8; ++t) {
            for (int i = 0; i < widths[run][t-1]; ++i) {
                verify(t);
                const bool last = t == 8 && i+1 == widths[run][t-1];
                const int a = (last && run == 0) ? 7 : std::min(budget, t-1);
                const int emitted = last ? 1 : a+1;
                if (!last) budget -= a;
                accept(t, a, emitted, ++ordinal, sent0, last);
                sent0 += emitted;
            }
        }
        assert(budget == 0 && sent0 == 5120);
    }
    assert(state.used == 109320 && !state.rejected);
}

int main(int argc, char** argv) {
    using namespace ista_trace;
    assert(argc == 2);
    start();
    if (!std::strcmp(argv[1], "off")) {
        assert(!state.data);
        Window w(false);
        Visit v(0, 1, 6, false);
        assert(!v.r && !current);
        stop();
        return 0;
    }
    assert(state.data);
    {
        Window prompt(true);
        Visit v(0, 1, 6, false);
        assert(!v.r);
    }
    if (!std::strcmp(argv[1], "overflow")) {
        state.used = capacity;
        Window w(false);
        Visit v(0, 1, 6, false);
        assert(!v.r && state.rejected == 1);
    } else if (!std::strcmp(argv[1], "unsupported")) {
        Window w(false);
        Visit v(0, 9, 6, true);
        assert(!v.r && state.rejected == 1);
    } else if (!std::strcmp(argv[1], "nonterminal_clip")) {
        verify(8);
        accept(8, 7, 1, 1, 1, false);
        assert(state.rejected == 1);
    } else if (!std::strcmp(argv[1], "dropped_window")) {
        verify(1);
        accept(1, 0, 1, 1, 0, false);
        verify(8);
        accept(8, 7, 8, 3, 2, true); // internal gap; decoder must refuse
    } else if (!std::strcmp(argv[1], "pair")) {
        pair();
    } else {
        assert(!std::strcmp(argv[1], "fixture"));
        int sent0 = 0;
        for (int t = 1; t <= 8; ++t) {
            verify(t);
            accept(t, t-1, t, t, sent0, t == 8);
            sent0 += t;
        }
        assert(state.used == 320 && !state.rejected);
    }
    stop();
}
