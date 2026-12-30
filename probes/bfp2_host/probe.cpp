// Driver only: all packing/unpacking here goes through the real Metalium API.
#include <tt-metalium/data_formats/bfloat16.hpp>
#include <tt-metalium/data_formats/bfloat2.hpp>
#include <bit>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <sys/prctl.h>
#include <vector>

namespace {
constexpr size_t side = 32, elements = side * side;

template <typename T>
void write(const std::string& path, const std::vector<T>& data) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.write(reinterpret_cast<const char*>(data.data()), data.size() * sizeof(T));
    out.close();
}

template <typename T>
void exercise(const std::vector<T>& input, const std::string& prefix) {
    const auto packed = ::pack_as_bfp2_tiles<T>(input, true, false);
    write(prefix + ".packed", packed);
    write(prefix + ".unpacked", ::unpack_bfp2_tiles_into_float_vec(packed, true, false));

    std::vector<T> face_major;
    face_major.reserve(input.size());
    for (size_t base = 0; base < input.size(); base += elements) {
        for (size_t face = 0; face < 4; ++face) {
            for (size_t row = 0; row < 16; ++row) {
                const auto it = input.begin() + base + (16 * (face / 2) + row) * side + 16 * (face % 2);
                face_major.insert(face_major.end(), it, it + 16);
            }
        }
    }
    write(prefix + ".face", ::pack_as_bfp2_tiles<T>(face_major, false, false));

    std::vector<uint32_t> singles;
    for (size_t base = 0; base < input.size(); base += elements) {
        const auto tile = ::pack_as_bfp2_tiles<T>({input.data() + base, elements}, true, false);
        singles.insert(singles.end(), tile.begin(), tile.end());
    }
    write(prefix + ".single", singles);
}
}  // namespace

int main() {
    static_assert(std::endian::native == std::endian::little);
    static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);
    if (prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) != 0 || !std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH")) {
        std::cerr << "Refusing to run without mock mode and core-dump suppression\n";
        return 1;
    }
    try {
        std::ifstream in("fixtures.f32le", std::ios::binary | std::ios::ate);
        const auto bytes = in.tellg();
        if (bytes <= 0 || bytes % (elements * sizeof(float)) != 0) {
            throw std::runtime_error("Expected whole 32x32 FP32 fixture tiles");
        }
        std::vector<float> fp32(static_cast<size_t>(bytes) / sizeof(float));
        in.seekg(0);
        if (!in.read(reinterpret_cast<char*>(fp32.data()), bytes)) {
            throw std::runtime_error("Could not read fixtures");
        }
        const std::vector<bfloat16> bf16(fp32.begin(), fp32.end());
        exercise(fp32, "fp32");
        exercise(bf16, "bf16");
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
