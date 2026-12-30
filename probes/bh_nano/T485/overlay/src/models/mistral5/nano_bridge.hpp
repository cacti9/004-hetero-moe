// N1: synchronous decoder-only boundary. Never part of a captured graph.
#pragma once
#include "nano_peer.h"
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <stdexcept>
#include <string_view>
#include <sys/stat.h>

namespace basalt::models::mistral5::nano_bridge {
constexpr int decoder_layers = 28, latent = 768, routes = 10, limit = 32;

inline constexpr std::string_view pack_path =
    "/home/thebe/ResourceVol/basalt-daily/models/Mistral-5-Nano-Preview-MXFP4.basalt";
inline bool matches_manifest(const struct stat& st) {
    return S_ISREG(st.st_mode) && st.st_size == 59214119810LL &&
           st.st_mtim.tv_sec == 1798603127LL && st.st_mtim.tv_nsec == 429653888L;
}
constexpr bool supported(int slots, int spec) {
    return slots >= 1 && slots <= 8 && (spec == 0 || spec == 4);
}
template<class Mtp, class Moe>
inline bool is_drafter(const Mtp* mtp, const Moe& mw) {
    return mtp && &mw == &mtp->moe;
}

// The C peer is process-wide. The successful model attach owns it until
// checked model shutdown. Storage survives a delayed DMA error; after any
// transfer/peer failure never reuse the buffers or execute a partial result.
class Bridge {
    std::mutex mutex;
    const void* owner = nullptr;
    bool poisoned = false, attempted = false;
    float x[limit * latent], y[limit * latent], weights[limit * routes];
    int32_t ids[limit * routes];

    [[noreturn]] void fail(const char* what) {
        poisoned = true;
        throw std::runtime_error(what);
    }
    void check(cudaError_t rc) {
        if (rc != cudaSuccess) fail(cudaGetErrorString(rc));
    }
public:
    bool start(const void* model) {
        std::lock_guard lock(mutex);
        if (!model || attempted || poisoned) return false;
        attempted = true;
        if (nano_start() != 0) { poisoned = true; return false; }
        owner = model;
        return true;
    }
    void stop(const void* model) noexcept {
        std::lock_guard lock(mutex);
        if (!owner || owner != model) return;
        owner = nullptr;
        // No status channel in Model::~Model. Do not let the process claim
        // success after a failed shutdown or a poisoned transfer.
        if (nano_stop() != 0 || poisoned) {
            std::fputs("mistral5: fatal Nano peer/shutdown error\n", stderr);
            std::fflush(stderr);
            std::_Exit(EXIT_FAILURE);
        }
    }
    void run(const void* model, int layer, int rows, float scale, const float* lat, const int32_t* choices,
             const float* rw, float* result, cudaStream_t stream) {
        std::lock_guard lock(mutex);
        if (poisoned || !owner || owner != model || layer < 0 || layer >= decoder_layers || rows <= 0 ||
            !std::isfinite(scale) || scale <= 0 || !lat || !choices || !rw || !result)
            fail("Nano: invalid decoder call");
        cudaStreamCaptureStatus status;
        check(cudaStreamIsCapturing(stream, &status));
        if (status != cudaStreamCaptureStatusNone) fail("Nano: decoder capture forbidden");
        check(cudaGetLastError());
        for (int base = 0; base < rows;) {
            const int n = std::min(limit, rows - base);
            const size_t row = (size_t) base;
            check(cudaMemcpyAsync(x, lat + row * latent, n * latent * sizeof(float), cudaMemcpyDeviceToHost, stream));
            check(cudaMemcpyAsync(ids, choices + row * routes, n * routes * sizeof(int32_t), cudaMemcpyDeviceToHost, stream));
            check(cudaMemcpyAsync(weights, rw + row * routes, n * routes * sizeof(float), cudaMemcpyDeviceToHost, stream));
            check(cudaStreamSynchronize(stream));
            for (int r = 0; r < n; ++r) {
                double sum = 0;
                for (int j = 0; j < routes; ++j) {
                    const int i = r * routes + j;
                    if (ids[i] < 0 || ids[i] >= 512 || !std::isfinite(weights[i]) || weights[i] < 0)
                        fail("Nano: invalid router output");
                    sum += weights[i];
                }
                if (std::abs(sum - scale) > 1e-4 * scale) fail("Nano: routed scale mismatch");
            }
            if (nano_forward(layer, n, x, ids, weights, y) != 0) fail("Nano: peer forward failed");
            for (int i = 0; i < n * latent; ++i)
                if (!std::isfinite(y[i])) fail("Nano: nonfinite peer output");
            check(cudaMemcpyAsync(result + row * latent, y, n * latent * sizeof(float), cudaMemcpyHostToDevice, stream));
            check(cudaStreamSynchronize(stream));
            base += n;
        }
    }
};
inline Bridge peer;
} // namespace basalt::models::mistral5::nano_bridge
