#include "gate.hpp"

#include <tt-metalium/data_formats/tile.hpp>
#include <tt-metalium/execution/distributed.hpp>
#include <tt-metalium/mesh/legacy/device.hpp>
#include <tt-metalium/workload/legacy/host_api.hpp>
#include <tt-metalium/workload/legacy/tensor_accessor_args.hpp>
#include <tt_stl/span.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <iostream>
#include <limits>
#include <set>
#include <string>

namespace gate_m8 {
namespace {
using namespace tt;
using namespace tt::tt_metal;
namespace d = tt::tt_metal::distributed;
using Buffer = std::shared_ptr<d::MeshBuffer>;

struct Binding {
    uint8_t index;
    uint32_t page;
    uint32_t height;
    DataFormat format;
};
std::array<Binding, 3> bindings(unsigned m) {
    need(m == 8 || m == 32, "unsupported physical M");
    return {{{CBIndex::c_0, bf16_page(m), m, DataFormat::Float16_b},
             {CBIndex::c_1, weight_page, 32, DataFormat::Bfp2_b},
             {CBIndex::c_16, bf16_page(m), m, DataFormat::Float16_b}}};
}
CircularBufferConfig config(Binding b) {
    CircularBufferConfig cfg(b.page, std::map<uint8_t, DataFormat>{{b.index, b.format}});
    cfg.set_page_size(b.index, b.page).set_tile_dims(b.index, tt::tt_metal::Tile({b.height, width}));
    return cfg;
}
std::vector<CoreCoord> owners(Shape s) {
    need((s.kt == 1 && s.nt == 1) || (s.kt == full_kt && s.nt == full_nt), "unsupported owner plan");
    std::vector<CoreCoord> v;
    for (unsigned n = 0; n < s.nt; ++n) v.emplace_back(n % 11, n / 11);
    return v;
}
CoreRangeSet core_set(const std::vector<CoreCoord>& v) {
    return CoreRangeSet(ttsl::Span<const CoreCoord>(v.data(), v.size()));
}

auto alloc(d::MeshDevice& dev, uint32_t pages, uint32_t page) {
    need(page != 0 && page % 64 == 0 && pages <= UINT32_MAX / page, "invalid DRAM page span or alignment");
    return d::MeshBuffer::create(d::ReplicatedBufferConfig{.size = pages * page},
        d::DeviceLocalBufferConfig{.page_size = page, .buffer_type = BufferType::DRAM}, &dev);
}
uint32_t addr(const Buffer& b) {
    need(b && b->address() <= UINT32_MAX, "invalid buffer address");
    return uint32_t(b->address());
}
struct Work {
    Buffer a, b, c;
    std::unique_ptr<d::MeshWorkload> launch;
};

Work build(d::MeshDevice& dev, Shape s, unsigned m, const Buffer& resident_weights, const std::filesystem::path& kernels) {
    const auto core_vec = owners(s);
    const auto cores = core_set(core_vec);
    const auto spec = bindings(m);
    Work w{alloc(dev, s.kt, spec[0].page), resident_weights, alloc(dev, s.nt, spec[2].page), nullptr};
    auto p = CreateProgram(dev);
    for (const auto entry : spec) CreateCircularBuffer(p, cores, config(entry));
    std::vector<uint32_t> read_ct, write_ct;
    TensorAccessorArgs(*w.a).append_to(read_ct);
    TensorAccessorArgs(*w.b).append_to(read_ct);
    TensorAccessorArgs(*w.c).append_to(write_ct);
    auto read = CreateKernel(p, (kernels / "reader.cpp").string(), cores,
        DataMovementConfig{.processor = DataMovementProcessor::RISCV_1, .noc = NOC::RISCV_1_default, .compile_args = read_ct});
    auto write = CreateKernel(p, (kernels / "writer.cpp").string(), cores,
        DataMovementConfig{.processor = DataMovementProcessor::RISCV_0, .noc = NOC::RISCV_0_default, .compile_args = write_ct});
    CreateKernel(p, (kernels / "compute.cpp").string(), cores,
        ComputeConfig{.math_fidelity = MathFidelity::HiFi4, .fp32_dest_acc_en = true, .compile_args = {s.kt}});
    for (unsigned n = 0; n < s.nt; ++n) {
        SetRuntimeArgs(p, read, core_vec[n], {addr(w.a), addr(w.b), n, s.kt, s.nt});
        SetRuntimeArgs(p, write, core_vec[n], {addr(w.c), n});
    }
    w.launch = std::make_unique<d::MeshWorkload>();
    w.launch->add_program(d::MeshCoordinateRange(dev.shape()), std::move(p));
    return w;
}

using Clock = std::chrono::steady_clock;
long long measure(d::MeshCommandQueue& q, Work& w) {
    const auto start = Clock::now();
    d::EnqueueMeshWorkload(q, *w.launch, false);
    d::Finish(q);
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}

void run_case(d::MeshDevice& dev, const Fixture& f, const std::filesystem::path& kernels) {
    validate_fixture_shape(f);
    auto weights = alloc(dev, f.shape.kt * f.shape.nt, weight_page);
    auto m32 = build(dev, f.shape, 32, weights, kernels);
    auto m8 = build(dev, f.shape, 8, weights, kernels);
    auto& q = dev.mesh_command_queue();
    Words o32(f.shape.nt * bf16_page(32) / 4), o8(f.shape.nt * bf16_page(8) / 4);
    auto read_and_check = [&] {
        d::EnqueueReadMeshBuffer(q, o32, m32.c, true);
        d::EnqueueReadMeshBuffer(q, o8, m8.c, true);
        check_outputs(f, o32, o8);
    };
    try {
        d::EnqueueWriteMeshBuffer(q, weights, f.weights, true);
        d::EnqueueWriteMeshBuffer(q, m32.a, f.a32, true);
        d::EnqueueWriteMeshBuffer(q, m8.a, f.a8, true);
        // Poison both complete outputs. A missing write must not pass on pre-existing zeros.
        std::fill(o32.begin(), o32.end(), 0x7fc17fc1u);
        std::fill(o8.begin(), o8.end(), 0x7fc17fc1u);
        d::EnqueueWriteMeshBuffer(q, m32.c, o32, true);
        d::EnqueueWriteMeshBuffer(q, m8.c, o8, true);
        const auto first32 = measure(q, m32);
        const auto first8 = measure(q, m8);
        read_and_check();
        std::cout << "K=" << f.shape.k() << " N=" << f.shape.n() << " rows=" << f.rows
                  << " first32_ns=" << first32 << " first8_ns=" << first8 << '\n';
        for (unsigned i = 0; i < 10; ++i) { measure(q, m32); measure(q, m8); }
        std::array<long long, 200> samples32, samples8;
        for (unsigned i = 0; i < 200; ++i) {
            // Counterbalance order but keep independent enqueue-through-Finish intervals.
            if (i % 2) { samples8[i] = measure(q, m8); samples32[i] = measure(q, m32); }
            else { samples32[i] = measure(q, m32); samples8[i] = measure(q, m8); }
        }
        read_and_check();
        auto report = [](auto& samples, const char* name) {
            std::sort(samples.begin(), samples.end());
            std::cout << name << " p50_ns=" << samples[99] << " p95_ns=" << samples[189]
                      << " p99_ns=" << samples[197] << '\n';
        };
        report(samples32, "M32"); report(samples8, "M8");
    } catch (...) {
        // Best-effort drain while MeshWorkload and buffers are still retained; no retry of a failed workload.
        try { d::Finish(q); } catch (...) { std::cerr << "gate_m8: queue drain failed on unwind\n"; }
        throw;
    }
}
} // namespace

void check_factory_metadata() {
    for (unsigned m : {8u, 32u}) {
        for (auto b : bindings(m)) {
            const auto cfg = config(b);
            const auto& t = cfg.tiles()[b.index].value();
            need(cfg.total_size() == b.page && cfg.page_sizes()[b.index] == b.page && cfg.data_formats()[b.index] == b.format,
                 "CB page or data format mismatch");
            need(t.get_height() == b.height && t.get_width() == 32 && t.get_num_faces() == (b.height == 8 ? 2 : 4) &&
                 t.get_face_shape()[0] == std::min(b.height, 16u) && t.get_face_shape()[1] == 16 &&
                 t.get_partial_face() == (b.height < 32) && !t.get_narrow_tile(), "CB geometry mismatch");
            need(b.page % 64 == 0, "page does not meet BH DRAM alignment");
            std::cout << "M=" << m << " CB=" << unsigned(b.index) << " page=" << b.page << " height=" << t.get_height()
                      << " faces=" << t.get_num_faces() << '\n';
        }
    }
    for (auto s : {short_gate, long_gate}) {
        auto cs = owners(s);
        const auto range = core_set(cs);
        need(range.num_cores() == s.nt && cs.size() == s.nt, "core mapping does not cover output");
        std::set<unsigned> pages;
        std::set<unsigned> coordinates;
        for (unsigned n = 0; n < s.nt; ++n) {
            const auto& c = cs[n];
            need(c.x < 11 && c.y < 10 && range.contains(c) && coordinates.insert(11 * c.y + c.x).second,
                 "missing or duplicate worker");
            for (unsigned k = 0; k < s.kt; ++k)
                need(pages.insert(k * s.nt + n).second, "duplicate weight page");
        }
        need(pages.size() == s.kt * s.nt && *pages.begin() == 0 && *pages.rbegin() == s.kt * s.nt - 1, "weight page coverage");
        std::cout << "K=" << s.k() << " owners=" << cs.size() << " weight_pages=" << pages.size() << '\n';
    }
}

void run_matched(d::MeshDevice& dev, const std::filesystem::path& fixtures, const std::filesystem::path& kernels) {
    need(fixtures.is_absolute() && kernels.is_absolute(), "fixture and kernel directories must be absolute");
    for (auto source : {"reader.cpp", "compute.cpp", "writer.cpp"})
        need(std::filesystem::is_regular_file(kernels / source), "missing kernel source");
    auto grid = dev.compute_with_storage_grid_size();
    need(dev.arch() == tt::ARCH::BLACKHOLE && dev.shape() == d::MeshShape(1, 1) && grid.x == 11 && grid.y == 10,
         "requires one Blackhole chip with the 11x10 worker grid");
    for (Shape s : {short_gate, long_gate})
        for (unsigned rows : {1u, 2u, 4u, 8u}) run_case(dev, load_fixture(fixtures, s, rows), kernels);
}
} // namespace gate_m8
