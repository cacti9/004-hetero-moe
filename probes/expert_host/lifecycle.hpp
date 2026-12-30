#pragma once
#include <exception>
#include <iostream>
#include <stdexcept>

namespace expert {
// Backend owns programs, buffers and readback storage; Fixture owns upload storage.
// No SDK submission may occur in open/build. Consider the queue dirty *before*
// the first SDK transfer: an enqueue may throw after partially submitting work.
template <class Backend> void run_session(Backend& b) {
    bool dirty = false;
    std::exception_ptr failure;
    try {
        b.open();
        b.build();
        dirty = true;
        b.submit();
    } catch (...) {
        failure = std::current_exception();
    }
    if (dirty) {
        try {
            b.drain();
            dirty = false;
        } catch (...) {
            std::cerr << "expert queue drain failed; retaining all resources through close\n";
            if (!failure) failure = std::current_exception();
        }
    }
    if (!dirty) b.release_work();
    if (b.has_device()) {
        try {
            if (!b.close()) throw std::runtime_error("explicit mesh close returned false");
        } catch (...) {
            // The SDK wrapper destructor calls close again and cannot surface a failure
            // safely. Do not enter it, or release possibly in-flight memory, on this path.
            b.fatal_close_failure(std::current_exception()); // must not return
            std::terminate();
        }
    }
    if (dirty) b.release_work(); // the explicit close completed before releasing resources
    b.release_wrapper();
    if (failure) std::rethrow_exception(failure);
}
} // namespace expert
