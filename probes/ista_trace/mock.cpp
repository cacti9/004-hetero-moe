// C++ producer and schema fixture, no Basalt libraries, device APIs or model files.
#include "ista_trace.hpp"
#include <cassert>
#include <cstring>

struct Lookup {
    int k = 6, experts[36]{};
    bool dev[36]{}, peer[36]{}, reading[36]{}, dropped[36]{}, fetched[36]{};
};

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
        stop();
        return 0;
    }
    if (!std::strcmp(argv[1], "unsupported")) {
        Window w(false);
        Visit v(0, 7, 6, true);
        assert(!v.r && state.rejected == 1);
        stop();
        return 0;
    }
    assert(!std::strcmp(argv[1], "fixture"));
    for (int t = 1; t <= 6; ++t) {
        {
            Window w(false);
            for (int il = 0; il < layers; ++il) {
                Visit v(il, t, 6, t > 1);
                assert(v.r);
                Lookup lk;
                int offsets[37]{};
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
        accept(t, t-1, t);
    }
    assert(state.used == 240 && !state.rejected);
    stop();
}
