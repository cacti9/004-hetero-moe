#pragma once
#include <openssl/evp.h>
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace expert {
namespace fs = std::filesystem;
using Bytes = std::vector<uint8_t>;
using Words = std::vector<uint32_t>;
using Bf16 = std::vector<uint16_t>;
constexpr unsigned tile = 32, elems = tile * tile, tile_words = elems / 2;
constexpr unsigned model = 5120, inner = 2304, bits=WEIGHT_BITS;
static_assert(bits==4 || bits==8);
constexpr unsigned bfp_page = bits==4?576:1088, sign_bit=1u<<(bits-1);
constexpr unsigned k_tiles = model / tile, n_tiles = inner / tile;
constexpr unsigned gx = 11, gy = 10, cores = gx * gy;

inline void need(bool condition, std::string_view msg) {
    if (!condition) throw std::runtime_error(std::string(msg));
}
inline unsigned rows_arg(std::string_view s) {
    for (unsigned rows : {1u, 2u, 4u, 8u, 32u}) if (s == std::to_string(rows)) return rows;
    throw std::runtime_error("unsupported row count");
}
struct Pin { std::string_view name; size_t bytes; std::string_view digest; };
inline constexpr Pin pins[] = {
#include "pins.inc"
};
inline std::string sha256(const Bytes& bytes) {
    std::array<unsigned char, 32> digest{};
    unsigned len = 0;
    need(EVP_Digest(bytes.data(), bytes.size(), digest.data(), &len, EVP_sha256(), nullptr) == 1 &&
             len == digest.size(), "SHA-256 calculation failed");
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    for (auto byte : digest) { result += hex[byte >> 4]; result += hex[byte & 15]; }
    return result;
}
inline Bytes verified(const fs::path& dir, std::string_view name, size_t size = 0) {
    auto pin = std::find_if(std::begin(pins), std::end(pins), [&](auto& p) { return p.name == name; });
    need(pin != std::end(pins) && (size == 0 || size == pin->bytes), "unrecognized pin or wrong contract size");
    const auto path = dir / name;
    need(fs::is_regular_file(path), "missing or nonregular file: " + path.string());
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    need(file && file.tellg() == std::streamoff(pin->bytes), "wrong file size: " + path.string());
    Bytes bytes(pin->bytes);
    file.seekg(0);
    need(bool(file.read(reinterpret_cast<char*>(bytes.data()), bytes.size())) &&
             file.peek() == std::char_traits<char>::eof() && !file.bad(), "could not read exact file: " + path.string());
    need(sha256(bytes) == pin->digest, "SHA-256 mismatch: " + path.string());
    return bytes;
}
inline void verify_kernels(const fs::path& dir) {
    for (auto name : {"reader.cpp", "writer.cpp", "compute.cpp", "activation_reader.cpp", "activation_compute.cpp"})
        (void)verified(dir, name);
}
inline Bf16 bf16_le(const Bytes& bytes) {
    need(bytes.size() % 2 == 0, "unaligned BF16 bytes");
    Bf16 out(bytes.size() / 2);
    for (size_t i = 0; i < out.size(); ++i) out[i] = uint16_t(bytes[2*i] | (uint16_t(bytes[2*i+1]) << 8));
    return out;
}
inline bool finite(uint16_t v) { return (v & 0x7f80u) != 0x7f80u; }
inline bool zero(uint16_t v) { return (v & 0x7fffu) == 0; }
inline float fp32(uint16_t v) { return std::bit_cast<float>(uint32_t(v) << 16); }
inline unsigned face_index(unsigned r, unsigned c) {
    return (2 * (r / 16) + c / 16) * 256 + (r % 16) * 16 + c % 16;
}
// Logical [32,width] -> tile-major stream of TL/TR/BL/BR 16x16 faces, two BF16 lanes/word.
inline Words tilize(const Bf16& logical, unsigned width) {
    need(width != 0 && width % tile == 0 && logical.size() == tile * width, "bad logical page shape");
    Words out(logical.size() / 2);
    for (unsigned t = 0; t < width / tile; ++t)
        for (unsigned r = 0; r < tile; ++r)
            for (unsigned c = 0; c < tile; ++c) {
                const auto p = face_index(r, c);
                out[t * tile_words + p / 2] |= uint32_t(logical[r * width + t * tile + c]) << (16 * (p % 2));
            }
    return out;
}
inline Bf16 untilize(const Words& raw, unsigned width) {
    need(width != 0 && width % tile == 0 && raw.size() == tile * width / 2, "bad readback word count");
    Bf16 out(tile * width);
    for (unsigned t = 0; t < width / tile; ++t)
        for (unsigned r = 0; r < tile; ++r)
            for (unsigned c = 0; c < tile; ++c) {
                const auto p = face_index(r, c);
                out[r * width + t * tile + c] = uint16_t(raw[t * tile_words + p / 2] >> (16 * (p % 2)));
            }
    return out;
}
inline Bf16 input_logical(const Bf16& pages, unsigned rows) {
    need(pages.size() == tile * model && rows > 0 && rows <= tile, "bad input page shape");
    Bf16 out(pages.size());
    for (unsigned t = 0; t < k_tiles; ++t)
        for (unsigned r = 0; r < tile; ++r)
            for (unsigned c = 0; c < tile; ++c) {
                const auto v = pages[t * elems + r * tile + c];
                need(finite(v), "nonfinite BF16 input");
                need(r < rows || zero(v), "nonzero input padding");
                out[r * model + t * tile + c] = v;
            }
    return out;
}
inline Words packed_weights(const Bytes& bytes, unsigned pages) {
    need(pages && bytes.size() == pages * bfp_page, "bad BFP page count");
    Words words(bytes.size() / 4);
    for (unsigned t = 0; t < pages; ++t) {
        const auto* page = bytes.data() + t * bfp_page;
        for (unsigned group = 0; group < 64; ++group) {
            const auto e = page[group];
            need(e != 255, "BFP nonfinite exponent");
            for (unsigned b = 0; b < 16; ++b) {
                const auto code = (page[64 + 2*bits*group + b*bits/8] >> ((b*bits)%8)) & (2*sign_bit-1);
                need(code != sign_bit, "BFP negative zero");
                need(e != 0 || code == 0, "BFP nonzero code with zero exponent");
            }
        }
    }
    for (size_t i = 0; i < words.size(); ++i)
        for (unsigned j = 0; j < 4; ++j) words[i] |= uint32_t(bytes[4*i+j]) << (8*j);
    return words;
}
struct Stage { const char* name; unsigned width; double rel, cosine, abs; };
// Fixed exploratory device-vs-packed bounds, never inferred from observed device data.
inline constexpr std::array<Stage, 4> stages{{
    {"gate", inner, 0.010, 0.9999, 0.125}, {"up", inner, 0.010, 0.9999, 0.125},
    {"hidden", inner, 0.030, 0.9990, 0.50}, {"output", model, 0.040, 0.9990, 0.25},
}};
using Readback = std::array<Words, stages.size()>;
struct Fixture { Words x, gate, up, down; std::array<Bf16, stages.size()> refs; };
inline void validate_ref(const Bf16& ref, unsigned width, unsigned rows) {
    need(ref.size() == tile * width && rows > 0 && rows <= tile, "bad oracle shape");
    for (unsigned r = 0; r < tile; ++r) {
        bool has_signal = false;
        for (unsigned c = 0; c < width; ++c) {
            const auto v = ref[r * width + c];
            need(finite(v), "nonfinite packed oracle");
            need(r < rows || zero(v), "nonzero packed oracle padding");
            has_signal |= !zero(v);
        }
        need(r >= rows || has_signal, "packed oracle active row has zero norm");
    }
}
inline Fixture load(const fs::path& dir, unsigned rows) {
    Fixture f;
    const auto suffix = "-r" + std::to_string(rows) + ".bf16";
    f.x = tilize(input_logical(bf16_le(verified(dir, "input" + suffix, tile * model * 2)), rows), model);
    f.gate = packed_weights(verified(dir, "gate.bfp", k_tiles * n_tiles * bfp_page), k_tiles * n_tiles);
    f.up = packed_weights(verified(dir, "up.bfp", k_tiles * n_tiles * bfp_page), k_tiles * n_tiles);
    f.down = packed_weights(verified(dir, "down.bfp", n_tiles * k_tiles * bfp_page), n_tiles * k_tiles);
    for (size_t i = 0; i < stages.size(); ++i) {
        auto& s = stages[i];
        f.refs[i] = bf16_le(verified(dir, std::string(s.name) + "-packed" + suffix, tile * s.width * 2));
        validate_ref(f.refs[i], s.width, rows);
    }
    return f;
}
struct Metrics {
    double relative_l2 = 0, max_row_relative_l2 = 0, min_row_cosine = 1, max_abs = 0;
    unsigned nonfinite = 0, nonzero_padding = 0;
    bool pass(const Stage& s) const {
        return nonfinite == 0 && nonzero_padding == 0 && relative_l2 <= s.rel &&
            max_row_relative_l2 <= s.rel && min_row_cosine >= s.cosine && max_abs <= s.abs;
    }
};
inline Metrics measure(const Bf16& got, const Bf16& ref, unsigned width, unsigned rows) {
    need(got.size() == ref.size() && ref.size() == tile * width && rows > 0 && rows <= tile, "bad comparison shape");
    Metrics m;
    double total_delta = 0, total_ref = 0;
    for (unsigned r = 0; r < tile; ++r) {
        double diff = 0, ref_norm = 0, got_norm = 0, dot = 0;
        for (unsigned c = 0; c < width; ++c) {
            const auto bits = got[r * width + c];
            m.nonzero_padding += r >= rows && !zero(bits);
            if (!finite(bits)) { ++m.nonfinite; continue; }
            if (r >= rows) continue;
            const double a = fp32(ref[r * width + c]), b = fp32(bits), delta = a - b;
            diff += delta * delta;
            ref_norm += a * a;
            got_norm += b * b;
            dot += a * b;
            m.max_abs = std::max(m.max_abs, std::abs(delta));
        }
        if (r >= rows) continue;
        total_delta += diff;
        total_ref += ref_norm;
        // Zero observed norm is a failure for any real fixture active row.
        m.max_row_relative_l2 = std::max(m.max_row_relative_l2, ref_norm ? std::sqrt(diff / ref_norm) : INFINITY);
        m.min_row_cosine = std::min(m.min_row_cosine, ref_norm && got_norm ? dot / std::sqrt(ref_norm * got_norm) : -1.0);
    }
    m.relative_l2 = total_ref ? std::sqrt(total_delta / total_ref) : INFINITY;
    return m;
}
inline bool compare(const Readback& raw, const Fixture& fixture, unsigned rows) {
    bool pass = true;
    for (size_t i = 0; i < stages.size(); ++i) {
        const auto& s = stages[i];
        const auto m = measure(untilize(raw[i], s.width), fixture.refs[i], s.width, rows);
        const bool ok = m.pass(s);
        std::cout << std::setprecision(8) << s.name << " packed rows=" << rows << " relative_l2=" << m.relative_l2
                  << " max_row_relative_l2=" << m.max_row_relative_l2 << " min_row_cosine=" << m.min_row_cosine
                  << " max_abs=" << m.max_abs << " nonfinite=" << m.nonfinite
                  << " nonzero_padding=" << m.nonzero_padding << " pass=" << ok << '\n';
        pass &= ok;
    }
    return pass;
}
} // namespace expert
