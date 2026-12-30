#pragma once
#include <algorithm>
#include <array>
#include <chrono>
#include <stdexcept>
#include <vector>

namespace bench {
// Only enqueue and the single synchronization are inside each clock interval.
template<class Backend, class Clock> auto dispatch(Backend& b, Clock& clock) {
    const auto start = clock();
    for (unsigned i = 0; i < 5; ++i) b.enqueue(i);
    b.finish();
    return clock() - start;
}
template<class Backend, class Clock> void run(Backend& b, Clock& clock) {
    b.upload();
    auto first = dispatch(b, clock);
    b.validate(); // validate the first dispatch before the measured steady-state series
    for (unsigned i = 0; i < 10; ++i) dispatch(b, clock);
    std::vector<decltype(first)> samples;
    samples.reserve(200);
    for (unsigned i = 0; i < 200; ++i) samples.push_back(dispatch(b, clock));
    b.validate();
    std::sort(samples.begin(), samples.end());
    // nearest rank, 1-indexed: 100, 190, 198 for n=200
    b.report(first, samples[99], samples[189], samples[197]);
}
}
