// Host-only T090 replay. Link the pinned x86 code, never the CUDA build.
#include "basalt/kernels/cpu/iq_avx512.hpp"
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"
#include <algorithm>
#include <cmath>
#include <cstring>

namespace {
constexpr int N = 5120, H = 2304, GU = N / 256 * 50, DOWN = H / 256 * 50;
constexpr int MATRIX = GU * H;
static_assert(3 * MATRIX == 6912000 && sizeof(block_iq1_s) == 50);

void cpu(const uint8_t* w, const float* x, float* y) {
    using namespace basalt::kernels::cpu;
    block_q8_K q[N / 256];
    const void* act[] = {q};
    float h[H];
    float* ff[] = {h};
    quantize_q8_K_avx512(x, q, N);
    iq1s_512_gu_rows(w, GU, MATRIX, N, 1, 1, false, 10, act, 1, ff, 0, H);
    quantize_q8_K_avx512(h, q, H);
    iq1s_512_rows(w + 2*MATRIX, DOWN, H, act, 1, &y, 0, N);
}

struct Q {
    float d;
    int8_t v[32];
};

// Only fields consumed by IQ1_S. In particular ds.y (half sum of floats) is NOT used.
bool quant(const float* x, int n, Q* q) {
    for (int i = 0; i < n; i += 32, ++q) {
        float a = 0;
        for (int j = 0; j < 32; ++j) {
            if (!std::isfinite(x[i+j])) return false;
            a = std::max(a, std::abs(x[i+j]));
        }
        float d = std::min(a / 127.f, 65504.f);
        if (a && !d) return false;
        for (int j = 0; j < 32; ++j)
            q->v[j] = d ? int(std::clamp(std::round(x[i+j] / d), -127.f, 127.f)) : 0;
        q->d = float(_Float16(d));
    }
    return true;
}

float dot(const uint8_t* row, const Q* q, int n) {
    float lane[32] = {};
    for (int k = 0; k < n / 32; ++k) {
        const auto* b = row + 50 * (k / 8);
        _Float16 dw;
        uint16_t h;
        std::memcpy(&dw, b, 2);
        std::memcpy(&h, b + 34 + 2*(k%8), 2);
        int dot8 = 0;
        // CPU grid = unpacked GPU grid - 1; integer eighths fold in the exact shift.
        for (int p = 0; p < 4; ++p) {
            unsigned id = b[2 + 4*(k%8) + p] | (((h >> (3*p)) & 7) << 8);
            auto* g = reinterpret_cast<const int8_t*>(&iq1s_grid[id]);
            for (int j = 0; j < 8; ++j)
                dot8 += (8*g[j] + ((h & 0x8000) ? -1 : 1)) * q[k].v[p*8+j];
        }
        float d = float(dw) * (1 + ((h >> 11) & 14)) * q[k].d;
        lane[k%32] = std::fma(d, dot8 * .125f, lane[k%32]);
    }
    for (int o = 16; o; o >>= 1)
        for (int i = 0; i < o; ++i) lane[i] += lane[i+o];
    return lane[0];
}

bool gpu(const uint8_t* w, const float* x, float* y) {
    Q q[N / 32];
    float h[H];
    if (!quant(x, N, q)) return false;
    for (int r = 0; r < H; ++r) {
        float g = std::min(dot(w+r*GU, q, N), 10.f);
        float u = std::clamp(dot(w+MATRIX+r*GU, q, N), -10.f, 10.f);
        h[r] = (g / (1.f + std::exp(-g))) * u;
    }
    if (!quant(h, H, q)) return false;
    for (int r = 0; r < N; ++r) y[r] = dot(w+2*MATRIX+r*DOWN, q, H);
    return true;
}
} // namespace

extern "C" int replay(const uint8_t* w, const float* x, float* y) {
    cpu(w, x, y);
    return gpu(w, x, y+N);
}

extern "C" int test_quant(const float* x, float* y) {
    block_q8_K b;
    basalt::kernels::cpu::quantize_q8_K_avx512(x, &b, 256);
    Q q[8];
    if (!quant(x, 256, q)) return 0;
    for (int i = 0; i < 256; ++i) {
        y[i] = b.d * b.qs[i];
        y[i+256] = q[i/32].d * q[i/32].v[i%32];
    }
    return 1;
}
