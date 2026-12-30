#include "gate.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <string>
#include <string_view>

namespace gate_m8 {
namespace {
using Bytes = std::vector<uint8_t>;
using Halves = std::vector<uint16_t>;
static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);
constexpr unsigned full_elems = 1024;

Bytes read_exact(const std::filesystem::path& p, size_t n) {
    need(std::filesystem::is_regular_file(p) && std::filesystem::file_size(p) == n, "wrong fixture file size");
    std::ifstream f(p, std::ios::binary);
    Bytes b(n);
    need(bool(f.read(reinterpret_cast<char*>(b.data()), n)) && f.peek() == EOF, "short or trailing fixture read");
    return b;
}
uint32_t u32(const uint8_t* b) {
    return uint32_t(b[0]) | uint32_t(b[1]) << 8 | uint32_t(b[2]) << 16 | uint32_t(b[3]) << 24;
}
uint16_t u16(const uint8_t* b) { return uint16_t(b[0] | unsigned(b[1]) << 8); }
float bf16_float(uint16_t v) { return std::bit_cast<float>(uint32_t(v) << 16); }
bool finite_bf16(uint16_t v) { return (v & 0x7f80u) != 0x7f80u; }
bool zero_bf16(uint16_t v) { return (v & 0x7fffu) == 0; }
uint16_t as_bf16(float v) {
    const uint32_t x = std::bit_cast<uint32_t>(v);
    return uint16_t((x + 0x7fffu + ((x >> 16) & 1u)) >> 16); // RNE; offline finite oracle only
}
uint16_t half(const Words& v, size_t i) { return uint16_t(v[i / 2] >> (16 * (i % 2))); }

void check_dims(Shape s, unsigned rows) {
    need((s.kt == 1 && s.nt == 1) || (s.kt == full_kt && s.nt == full_nt), "unsupported gate dimensions");
    need(rows == 1 || rows == 2 || rows == 4 || rows == 8, "unsupported active row count");
}

// Packer walks complete faces, including the two separate 8x16 faces of M8.
Words pack(const Halves& pages32, unsigned m) {
    need((m == 8 || m == 32) && pages32.size() % full_elems == 0, "invalid BF16 pack shape");
    const unsigned fr = std::min(m, 16u);
    Words out;
    out.reserve(pages32.size() / full_elems * m * 16);
    for (size_t base = 0; base < pages32.size(); base += full_elems) {
        for (unsigned top = 0; top < m; top += fr) {
            for (unsigned left = 0; left < width; left += 16) {
                for (unsigned r = 0; r < fr; ++r) {
                    for (unsigned c = 0; c < 16; c += 2) {
                        const size_t i = base + (top + r) * width + left + c;
                        out.push_back(uint32_t(pages32[i]) | uint32_t(pages32[i + 1]) << 16);
                    }
                }
            }
        }
    }
    return out;
}

// Independent position calculation for readers: tile pages concatenate along N (or K for A).
Halves unpack(const Words& tiled, unsigned m, unsigned n_tiles) {
    need((m == 8 || m == 32) && tiled.size() == size_t(m) * 16 * n_tiles, "wrong BF16 result word count");
    const unsigned h = m == 8 ? 8 : 16;
    const unsigned n = width * n_tiles;
    Halves out(size_t(m) * n);
    for (unsigned r = 0; r < m; ++r) {
        for (unsigned c = 0; c < n; ++c) {
            const unsigned f = 2 * (r / h) + (c % 32) / 16;
            const size_t face_idx = (size_t(c / 32) * m * width) + (f * h + r % h) * 16 + c % 16;
            out[size_t(r) * n + c] = half(tiled, face_idx);
        }
    }
    return out;
}

std::vector<float> cpu_projection(const Fixture& f, const Halves& a_page_major, const Bytes& weights) {
    const auto [kt, nt] = f.shape;
    std::vector<double> sums(size_t(32) * f.shape.n(), 0.0);
    for (unsigned k_tile = 0; k_tile < kt; ++k_tile) {
        for (unsigned n_tile = 0; n_tile < nt; ++n_tile) {
            const auto* b = weights.data() + (size_t(k_tile) * nt + n_tile) * weight_page;
            for (unsigned k = 0; k < 32; ++k) {
                // Iterate logical (K,N) rather than binary-byte order to test face placement.
                float w[32];
                for (unsigned n = 0; n < 32; ++n) {
                    unsigned i = ((k / 16) * 2 + n / 16) * 256 + (k % 16) * 16 + n % 16;
                    unsigned code = (b[64 + i / 4] >> (2 * (i % 4))) & 3u;
                    unsigned exp = b[i / 16];
                    need(code != 2 && exp != 255 && (!code || exp != 0), "invalid BFP2_B code or exponent");
                    w[n] = code == 0 ? 0.f : std::ldexp(code == 1 ? 1.f : -1.f, int(exp) - 127);
                }
                for (unsigned r = 0; r < f.rows; ++r) {
                    const double a = bf16_float(a_page_major[k_tile * full_elems + r * width + k]);
                    double* dst = sums.data() + size_t(r) * f.shape.n() + n_tile * width;
                    for (unsigned n = 0; n < 32; ++n) dst[n] += a * double(w[n]);
                }
            }
        }
    }
    std::vector<float> result(sums.begin(), sums.end());
    need(std::all_of(result.begin(), result.end(), [](float v) { return std::isfinite(v); }), "nonfinite CPU oracle");
    return result;
}

void check_metrics(const Halves& got, const std::vector<float>& oracle, unsigned n, unsigned rows, const char* label) {
    need(got.size() % n == 0 && got.size() >= rows * n && oracle.size() >= rows * n, "bad comparator shape");
    double sum2 = 0, ref2 = 0, worst = 0, maxabs = 0;
    auto relative = [](double d2, double r2) { return r2 > 0 ? std::sqrt(d2 / r2) : (d2 == 0 ? 0. : INFINITY); };
    for (size_t r = 0; r < got.size() / n; ++r) {
        double row_err = 0, row_ref = 0;
        for (unsigned c = 0; c < n; ++c) {
            size_t i = r * n + c;
            need(finite_bf16(got[i]), "nonfinite output BF16");
            if (r >= rows) {
                need(zero_bf16(got[i]), "nonzero output padding");
                continue;
            }
            const double ref = oracle[i];
            need(std::isfinite(ref), "nonfinite output oracle");
            const double d = double(bf16_float(got[i])) - ref;
            row_err += d * d; row_ref += ref * ref;
            maxabs = std::max(maxabs, std::abs(d));
        }
        sum2 += row_err; ref2 += row_ref;
        worst = std::max(worst, relative(row_err, row_ref));
    }
    const double rel = relative(sum2, ref2);
    std::cout << label << " rel_l2=" << rel << " worst_row=" << worst << " max_abs=" << maxabs << '\n';
    // Exploratory per-projection thresholds from T039, not device-qualified M8 limits.
    need(rel <= 0.01 && worst <= 0.01 && maxabs <= 0.125, "oracle or paired output mismatch");
}

Words simulated_output(const Fixture& f, unsigned m) {
    Halves pages(size_t(f.shape.nt) * full_elems);
    for (unsigned tile = 0; tile < f.shape.nt; ++tile)
        for (unsigned r = 0; r < f.rows; ++r)
            for (unsigned c = 0; c < width; ++c)
                pages[tile * full_elems + r * width + c] = as_bf16(f.oracle[r * f.shape.n() + tile * width + c]);
    return pack(pages, m);
}

void must_fail(const Fixture& f, const Words& a32, const Words& a8, std::string_view expected) {
    try { check_outputs(f, a32, a8); }
    catch (const std::runtime_error& e) {
        need(std::string_view(e.what()) == expected, "negative case rejected for wrong reason");
        return;
    }
    throw std::runtime_error("negative case accepted");
}
} // namespace

void validate_fixture_shape(const Fixture& f) {
    check_dims(f.shape, f.rows);
    const auto [kt, nt] = f.shape;
    need(f.a32.size() == size_t(kt) * bf16_page(32) / 4 && f.a8.size() == size_t(kt) * bf16_page(8) / 4 &&
         f.weights.size() == size_t(kt) * nt * weight_page / 4 && f.oracle.size() == size_t(32) * f.shape.n(),
         "fixture buffer lengths disagree with shape");
}

Fixture load_fixture(const std::filesystem::path& dir, Shape s, unsigned rows) {
    check_dims(s, rows);
    const std::string suffix = "-r" + std::to_string(rows);
    auto a = read_exact(dir / ("input" + suffix + ".bf16"), full_kt * bf16_page(32));
    auto b = read_exact(dir / "gate.bfp2", full_kt * full_nt * weight_page);
    // Short case is the first K tile and first output tile; do not slice the full-K output as its reference.
    b.resize(size_t(s.kt) * s.nt * weight_page);
    Fixture f{s, rows, {}, {}, {}, {}};
    Halves a16(size_t(s.kt) * full_elems);
    for (unsigned k = 0; k < s.kt; ++k) {
        for (unsigned i = 0; i < full_elems; ++i) {
            auto v = u16(&a[2 * (k * full_elems + i)]);
            need(finite_bf16(v) && (i / width < rows || zero_bf16(v)), "invalid input BF16 or padding");
            a16[k * full_elems + i] = v;
        }
    }
    f.a8 = pack(a16, 8);
    f.a32 = pack(a16, 32);
    f.weights.resize(b.size() / 4);
    for (size_t i = 0; i < f.weights.size(); ++i) f.weights[i] = u32(b.data() + i * 4);
    f.oracle = cpu_projection(f, a16, b);
    validate_fixture_shape(f);

    for (unsigned m : {8u, 32u}) {
        auto back = unpack(m == 8 ? f.a8 : f.a32, m, s.kt);
        for (unsigned r = 0; r < m; ++r)
            for (unsigned c = 0; c < s.k(); ++c)
                need(back[r * s.k() + c] == a16[(c / 32) * full_elems + r * width + c % 32], "activation face roundtrip mismatch");
    }
    if (s.kt == full_kt) {
        auto stored = read_exact(dir / ("oracle-packed" + suffix + ".f32"), f.oracle.size() * 4);
        double max_difference = 0;
        for (size_t i = 0; i < f.oracle.size(); ++i) {
            float ref = std::bit_cast<float>(u32(stored.data() + i * 4));
            need(std::isfinite(ref) && (i / s.n() < rows || ref == 0), "invalid T022 oracle or padding");
            max_difference = std::max(max_difference, std::abs(double(ref) - f.oracle[i]));
            f.oracle[i] = ref;
        }
        need(max_difference <= 2e-5, "independent packed oracle differs from T022");
        std::cout << "independent T022 oracle cross-check max_abs=" << max_difference << '\n';
    }
    return f;
}

void check_outputs(const Fixture& f, const Words& out32, const Words& out8) {
    validate_fixture_shape(f);
    auto a = unpack(out32, 32, f.shape.nt);
    auto b = unpack(out8, 8, f.shape.nt);
    check_metrics(a, f.oracle, f.shape.n(), f.rows, "M32 vs packed oracle");
    check_metrics(b, f.oracle, f.shape.n(), f.rows, "M8 vs packed oracle");
    std::vector<float> paired(a.size());
    std::transform(a.begin(), a.end(), paired.begin(), bf16_float);
    check_metrics(b, paired, f.shape.n(), f.rows, "M8 vs M32");
}

void check_oracles(const std::filesystem::path& dir) {
    // Face-tagged (raw lane) sentinels: right short face starts at lane 128, not 256;
    // lower full face starts at lane 512. Also test cross-tile placement with a second page.
    Halves sentinels(2 * full_elems);
    for (unsigned i = 0; i < sentinels.size(); ++i) sentinels[i] = uint16_t(i + 17);
    auto s8 = pack(sentinels, 8), s32 = pack(sentinels, 32);
    need(half(s8, 128) == 33 && half(s8, 127) == 256 && half(s8, 256) == 1041 &&
         half(s32, 256) == 33 && half(s32, 512) == 529, "face-tagged sentinel mismatch");
    // Exact corner test of the independently written BFP2_B/CPU projection, with
    // hand-authored bytes in all four faces, both signs and three exponent scales.
    Fixture edge{short_gate, 8, {}, {}, {}, {}};
    Bytes w(weight_page, 0);
    w[0] = 127; w[16] = 128; w[32] = 126; w[48] = 127;
    w[64] = 1; w[128] = 3; w[195] = 3 << 6; w[259] = 1 << 6;
    Halves x(full_elems);
    x[0] = 0x4000; x[16] = 0xbf80; x[7 * 32] = 0xbf80; x[7 * 32 + 16] = 0x4000;
    auto result = cpu_projection(edge, x, w);
    std::vector<float> exact(full_elems);
    exact[0] = 2; exact[16] = -4; exact[15] = 0.5f; exact[31] = -1;
    exact[7 * 32] = -1; exact[7 * 32 + 16] = 2; exact[7 * 32 + 15] = -1; exact[7 * 32 + 31] = 2;
    need(result == exact, "signed four-face CPU oracle mismatch");
    std::cout << "signed four-face CPU oracle exact\n";
    unsigned rejected = 0;
    for (Shape s : {short_gate, long_gate}) {
        for (unsigned rows : {1u, 2u, 4u, 8u}) {
            std::cout << "offline K=" << s.k() << " N=" << s.n() << " rows=" << rows << '\n';
            auto f = load_fixture(dir, s, rows);
            auto a = simulated_output(f, 32), b = simulated_output(f, 8);
            check_outputs(f, a, b);
            auto short_b = b; short_b.pop_back();
            must_fail(f, a, short_b, "wrong BF16 result word count");
            auto nonfinite = b; nonfinite[0] |= 0x7f80u;
            must_fail(f, a, nonfinite, "nonfinite output BF16");
            if (rows < 8) {
                auto pad = b; pad[rows * 8] |= 1u;
                must_fail(f, a, pad, "nonzero output padding");
            }
            auto corrupt = b; corrupt[0] = 0xc2c842c8u;
            must_fail(f, a, corrupt, "oracle or paired output mismatch");
            rejected += rows < 8 ? 4 : 3;
        }
    }
    std::cout << "all CPU oracle/layout cases passed; rejected " << rejected << " injected bad readbacks\n";
}
} // namespace gate_m8
