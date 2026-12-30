// Offline scheduling contract only: not a Metalium program or a device launcher.
#include <array>
#include <cassert>
#include <cstdint>
#include <iostream>

struct Assignment { uint32_t wave, x, y, nt; };
constexpr Assignment down_assignment(uint32_t nt) {
    const uint32_t local = nt % 110;
    return {nt / 110, local % 11, local / 11, nt};
}
int main() {
    std::array<bool, 160> seen{};
    std::array<std::array<bool, 110>, 2> occupied{};
    for (uint32_t nt = 0; nt < 160; ++nt) {
        auto a = down_assignment(nt);
        assert(a.wave < 2 && a.x < 11 && a.y < 10 && !seen[a.nt]);
        assert(!occupied[a.wave][a.y * 11 + a.x]);
        seen[a.nt] = true;
        occupied[a.wave][a.y * 11 + a.x] = true;
        std::cout << a.wave << ' ' << a.x << ' ' << a.y << ' ' << a.nt << '\n';
    }
    for (bool b : seen) assert(b);
}
