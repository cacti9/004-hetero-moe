// Reuse the frozen T031 factory, fixture verification, environment guards and cleanup.
#define main t031_host_main_not_used
#include "../expert_host/host.cpp"
#undef main
#include "benchmark.hpp"
#include <chrono>

namespace expert {
#ifdef EXPERT_ENABLE_PHYSICAL
struct BenchBackend : MetalBackend {
    unsigned rows;
    BenchBackend(ChipId id, const Fixture& f, std::string k, unsigned r)
        : MetalBackend{id, f, std::move(k)}, rows(r) {}
    void upload() {
        auto& q = dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q, work.x, fixture.x, true);
        d::EnqueueWriteMeshBuffer(q, work.g, fixture.gate, true);
        d::EnqueueWriteMeshBuffer(q, work.u, fixture.up, true);
        d::EnqueueWriteMeshBuffer(q, work.down, fixture.down, true);
    }
    void enqueue(unsigned i) { d::EnqueueMeshWorkload(dev->mesh_command_queue(), *work.stages.at(i), false); }
    void finish() { d::Finish(dev->mesh_command_queue()); }
    void validate() {
        auto& q = dev->mesh_command_queue();
        std::array buffers{work.gate_out, work.up_out, work.hidden, work.out};
        for (size_t i = 0; i < raw.size(); ++i) d::EnqueueReadMeshBuffer(q, raw[i], buffers[i], true);
        need(compare(raw, fixture, rows), "benchmark stage validation failed");
    }
    template<class Duration> void report(Duration first, Duration p50, Duration p95, Duration p99) {
        auto ns = [](Duration d) { return std::chrono::duration_cast<std::chrono::nanoseconds>(d).count(); };
        std::cout << "rows=" << rows << " first_ns=" << ns(first) << " warmups=10 samples=200 p50_ns=" << ns(p50)
                  << " p95_ns=" << ns(p95) << " p99_ns=" << ns(p99) << " (host wall time, nearest rank)\n";
    }
    void submit() {
        auto clock = [] { return std::chrono::steady_clock::now(); };
        bench::run(*this, clock);
    }
};
#endif
}
int main(int argc, char** argv) {
    using namespace expert;
    std::cout << std::unitbuf;
    try {
        if (argc == 2 && std::string_view(argv[1]) == "--self-test") {
            core_dump_guard(); run_self_tests(); return 0;
        }
        if (argc != 6 || std::string_view(argv[5]) != "--physical-authorized") {
            std::cerr << "usage: expert_bench ROWS /absolute/fixture /absolute/kernels 11x10 --physical-authorized\n"; return 2;
        }
#ifndef EXPERT_ENABLE_PHYSICAL
        std::cerr << "physical execution disabled in offline build\n"; return 2;
#else
        core_dump_guard();
        const auto rows = rows_arg(argv[1]);
        const fs::path fixture = argv[2], kernels = argv[3];
        need(fixture.is_absolute() && kernels.is_absolute(), "fixture and kernel paths must be absolute");
        need(std::string_view(argv[4]) == "11x10", "requires approved grid 11x10");
        verify_plan(); verify_kernels(kernels);
        auto f = load(fixture, rows);
        verify_upload_layout(f, fixture, rows);
        BenchBackend b{gated_chip(), f, kernels.string(), rows};
        run_session(b);
        return 0;
#endif
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
    catch (...) { std::cerr << "unknown benchmark error\n"; return 1; }
}
