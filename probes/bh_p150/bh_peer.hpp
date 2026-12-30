// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstdint>
#include <memory>
#include <string>

namespace p150 {
// One producer (the engine lane), one in-flight job. The caller checks bank
// provenance before construction and the layer profile before opting in.
class BhP150Peer {
public:
    enum class Mode { bar1, dma1, dma0, dual, mixed };
    explicit BhP150Peer(const std::string& directory, int width, Mode mode);
    ~BhP150Peer();
    int expert(int layer, int rank_within_bank) const;
    bool owns(int layer, int expert) const noexcept;
    // ids is [T,6], -1 for all non-participating positions. Snapshot x and
    // weights before returning. Empty job returns 0 and needs no finish.
    int start(int layer, int T, const float* x, const int32_t* ids, const float* weights, bool prefill);
    // Emits the already weighted sum [T,5120]; zero where the token had no hit.
    void finish(float* dst);
    void close();
private:
    struct State;
    std::unique_ptr<State> s;
};
}
