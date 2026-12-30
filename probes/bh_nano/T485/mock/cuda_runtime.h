#pragma once
// CPU-only test. Deferred copies require explicit sync on the producing stream.
#include <cassert>
#include <cstring>
#include <vector>
using cudaStream_t = int;
enum cudaError_t { cudaSuccess, cudaMockError };
enum cudaStreamCaptureStatus { cudaStreamCaptureStatusNone, cudaStreamCaptureStatusActive };
enum cudaMemcpyKind { cudaMemcpyDeviceToHost, cudaMemcpyHostToDevice };
struct Copy { void* d; const void* s; size_t bytes; cudaMemcpyKind kind; };
inline std::vector<Copy> pending;
inline int syncs, fail_sync, copies, fail_copy;
inline bool capturing, launch_error;
inline cudaError_t cudaGetLastError() { return launch_error ? cudaMockError : cudaSuccess; }
inline const char* cudaGetErrorString(cudaError_t) { return "mock error"; }
inline cudaError_t cudaStreamIsCapturing(cudaStream_t st, cudaStreamCaptureStatus* out) {
    assert(st == 17);
    *out = capturing ? cudaStreamCaptureStatusActive : cudaStreamCaptureStatusNone;
    return cudaSuccess;
}
inline cudaError_t cudaMemcpyAsync(void* d, const void* s, size_t bytes, cudaMemcpyKind kind, cudaStream_t st) {
    assert(st == 17);
    if (++copies == fail_copy) return cudaMockError;
    pending.push_back({d,s,bytes,kind});
    return cudaSuccess;
}
inline cudaError_t cudaStreamSynchronize(cudaStream_t st) {
    assert(st == 17);
    if (++syncs == fail_sync) return cudaMockError;
    assert(pending.size() == 3 || pending.size() == 1);
    for (auto& c : pending) {
        assert(c.kind == (pending.size()==3 ? cudaMemcpyDeviceToHost : cudaMemcpyHostToDevice));
        std::memcpy(c.d,c.s,c.bytes);
    }
    pending.clear();
    return cudaSuccess;
}
