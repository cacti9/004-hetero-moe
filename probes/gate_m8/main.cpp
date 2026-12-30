#include "gate.hpp"
#include <iostream>
#include <string_view>

int main(int argc, char** argv) {
    if (argc != 3 || std::string_view(argv[1]) != "--offline-check") {
        std::cerr << "usage: gate_m8_offline --offline-check ABSOLUTE_T022_DIR (no device mode)\n";
        return 2;
    }
    try {
        const std::filesystem::path fixtures(argv[2]);
        gate_m8::need(fixtures.is_absolute(), "fixture directory must be absolute");
        gate_m8::check_factory_metadata();
        gate_m8::check_oracles(fixtures);
    } catch (const std::exception& e) {
        std::cerr << "gate_m8 offline: " << e.what() << '\n';
        return 1;
    }
}
