#pragma once

#include <cstdint>
#include <filesystem>
#include <stdexcept>
#include <vector>

namespace tt::tt_metal::distributed { class MeshDevice; }

namespace gate_m8 {
using Words = std::vector<uint32_t>;
inline constexpr unsigned weight_page = 320;
inline constexpr unsigned full_kt = 160;
inline constexpr unsigned full_nt = 72;
inline constexpr unsigned width = 32;

inline void need(bool pass, const char* why) {
    if (!pass) throw std::runtime_error(why);
}

struct Shape {
    unsigned kt, nt;
    unsigned n() const { return nt * width; }
    unsigned k() const { return kt * width; }
};
inline constexpr Shape short_gate{1, 1}, long_gate{full_kt, full_nt};
inline constexpr unsigned bf16_page(unsigned m) { return m * width * sizeof(uint16_t); }

struct Fixture {
    Shape shape;
    unsigned rows;
    Words a8, a32, weights;
    std::vector<float> oracle; // physical 32 rows, row-major across N
};

Fixture load_fixture(const std::filesystem::path& dir, Shape shape, unsigned rows);
void validate_fixture_shape(const Fixture& f);
void check_outputs(const Fixture& f, const Words& out32, const Words& out8);
void check_factory_metadata(); // exercises the real CB configuration and core mapping without a MeshDevice
void check_oracles(const std::filesystem::path& dir);

// Intentionally not wired to main: a future separately reviewed caller owns the mesh and lifecycle.
// First K32, then K5120. Matched r1/2/4/8 pairs; stop on validation or runtime failure.
void run_matched(tt::tt_metal::distributed::MeshDevice& dev, const std::filesystem::path& fixtures,
                 const std::filesystem::path& kernels);
} // namespace gate_m8
