// Independent negative control: compile the original producer unmodified and show
// its behavior on synthetic widths only. No T070 file or session data is mounted.
#include "/v1.hpp"
#include <cassert>
#include <cstdio>

struct Lookup {
    int k = 6, experts[6] = {0,1,2,3,4,5};
    bool dev[6]{}, peer[6]{}, reading[6]{}, dropped[6]{}, fetched[6]{};
};

int main() {
    using namespace ista_trace;
    start();
    assert(state.data);
    auto feed = [](int rows) {
        Window w(false);
        for (int il = 0; il < layers; ++il) {
            Visit v(il, rows, 6, rows > 1);
            assert(bool(v.r) == (rows <= 6));
            Lookup lk;
            int offsets[7];
            for (int i = 0; i <= 6; ++i) offsets[i] = i*rows;
            for (int s = ids_ready; s <= file_done; ++s) v.stamp((Stamp) s);
            v.finish(lk, rows == 1 ? nullptr : offsets, true, false, false, true);
        }
        accept(rows, 0, 1);
    };
    // Artificial ordering: five supported, one unsupported, rest grouped by width.
    for (int i = 0; i < 5; ++i) feed(1);
    feed(7);
    int more[8] = {0,456,514,581,369,647,59,101};
    for (int t = 1; t <= 8; ++t)
        for (int i = 0; i < more[t-1]; ++i) feed(t);
    int marked = 0;
    for (uint32_t i = 39; i < state.used; i += 40)
        if (state.data[i].emitted) ++marked;
    assert(state.used == 102880 && state.rejected == 6440 && marked == 5);
    std::printf("EXPECTED REFUSAL: synthetic v1 records %u, rejections %u, markers %d\n",
                state.used, state.rejected, marked);
    stop();
}
