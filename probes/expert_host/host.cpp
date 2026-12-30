#include "fixture.hpp"
#include "factory.hpp"
#include "lifecycle.hpp"
#include <tt-metalium/data_formats/bfloat16.hpp>
#include <tt-metalium/data_formats/tilize_utils.hpp>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <cstdlib>
#include <set>
#include <utility>

#ifdef EXPERT_ENABLE_PHYSICAL
#include <tt-metalium/discovery/cluster.hpp>
#include <tt-umd/cluster_descriptor.hpp>
#endif

namespace expert {
void core_dump_guard() {
    rlimit limits{0, 0};
    need(setrlimit(RLIMIT_CORE, &limits) == 0 && prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) == 0 &&
             getrlimit(RLIMIT_CORE, &limits) == 0 && limits.rlim_cur == 0 && limits.rlim_max == 0 &&
             prctl(PR_GET_DUMPABLE, 0L, 0L, 0L, 0L) == 0, "core dump suppression failed");
    std::cout << "RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0\n";
}

void verify_plan() {
    std::array<bool, k_tiles> seen{};
    for (const auto& [base, count] : {std::pair{0u, cores}, std::pair{cores, k_tiles - cores}}) {
        full_expert::validate_projection(n_tiles, k_tiles, base, count);
        const auto logical = full_expert::cores(count);
        const auto ranges = full_expert::core_set(logical);
        need(ranges.num_cores() == count, "wrong worker count");
        for (unsigned i = 0; i < count; ++i) {
            const auto nt = base + i;
            need(logical[i] == CoreCoord(i % gx, i / gx) && ranges.contains(logical[i]) && !seen.at(nt), "bad wave coverage");
            need(full_expert::reader_args(100, 200, nt, n_tiles, k_tiles) == Words{100, 200, nt, n_tiles, k_tiles},
                 "bad down reader arguments");
            seen[nt] = true;
        }
    }
    need(std::all_of(seen.begin(), seen.end(), [](bool used) { return used; }), "missing down tile");
    full_expert::validate_projection(k_tiles, n_tiles, 0, n_tiles);
}

// Metalium's independent untilization path validates each packed upload lane.
void verify_upload_layout(const Fixture& f, const fs::path& dir, unsigned rows) {
    const auto input = bf16_le(verified(dir, "input-r" + std::to_string(rows) + ".bf16", tile * model * 2));
    for (unsigned t = 0; t < k_tiles; ++t) {
        std::vector<bfloat16> face(elems);
        for (unsigned p = 0; p < elems; ++p)
            face[p] = std::bit_cast<bfloat16>(uint16_t(f.x[t * tile_words + p / 2] >> (16 * (p % 2))));
        auto row = untilize_nfaces(face, tile, tile);
        need(row.size() == elems, "Metalium upload layout check size mismatch");
        for (unsigned p = 0; p < elems; ++p)
            need(std::bit_cast<uint16_t>(row[p]) == input[t * elems + p], "Metalium upload layout mismatch");
    }
}

#ifdef EXPERT_ENABLE_PHYSICAL
constexpr std::string_view reserved_bdf = "0000:19:00.0";
ChipId gated_chip() {
    const auto* visible = std::getenv("TT_VISIBLE_DEVICES");
    const auto* dram = std::getenv("TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES");
    need(visible && visible == reserved_bdf && dram && std::string_view(dram) == "0" &&
             !std::getenv("TT_METAL_SIMULATOR") && !std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH") &&
             !std::getenv("TT_METAL_EMULE_MODE") && !std::getenv("TT_METAL_SLOW_DISPATCH_MODE"),
         "physical environment requires reserved BDF, DRAM programmable cores off, fast dispatch and no simulation");
    std::cout << "begin physical discovery (TT_VISIBLE_DEVICES=" << reserved_bdf << ")\n";
    need(GetNumAvailableDevices() == 1 && GetNumPCIeDevices() == 1, "expected exactly one available PCIe device");
    const auto path = SerializeClusterDescriptor();
    const auto desc = umd::ClusterDescriptor::create_from_yaml(path);
    need(bool(desc), "missing cluster descriptor");
    const auto& bdfs = desc->get_chip_pci_bdfs();
    const auto& mmio = desc->get_chips_with_mmio();
    need(desc->get_arch() == tt::ARCH::BLACKHOLE && desc->get_number_of_chips() == 1 &&
             bdfs.size() == 1 && mmio.size() == 1 && bdfs.begin()->second == reserved_bdf &&
             mmio.begin()->first == bdfs.begin()->first && mmio.begin()->second == 1,
         "expected exactly reserved Blackhole BDF and physical PCI device 1");
    std::cout << "descriptor=" << path << " logical=" << bdfs.begin()->first << " BDF=" << reserved_bdf << " physical=1\n";
    return bdfs.begin()->first;
}

struct MetalBackend {
    ChipId id;
    const Fixture& fixture;
    std::string kernels;
    std::shared_ptr<d::MeshDevice> dev{};
    full_expert::Work work{};
    Readback raw{}; // must live through error-path Finish/close, even on partial read submission

    void open() {
        // Pinned SDK default is one command queue; all expert work uses that queue.
        dev = d::MeshDevice::create_unit_mesh(id);
        need(bool(dev), "create_unit_mesh returned null");
    }
    bool has_device() const noexcept { return bool(dev); }
    void build() {
        need(dev->compute_with_storage_grid_size() == CoreCoord(gx, gy), "live grid differs from approved 11x10");
        const auto& ids = dev->get_sub_device_ids();
        need(ids.size() == 1, "expected a single compute sub-device");
        const auto available = dev->worker_cores(HalProgrammableCoreType::TENSIX, ids.front());
        need(available.num_cores() == cores && dev->num_worker_cores(HalProgrammableCoreType::TENSIX, ids.front()) == cores,
             "live TENSIX worker count is not 110");
        std::set<std::pair<unsigned, unsigned>> translated;
        for (const auto& logical : full_expert::cores(cores)) {
            need(available.contains(logical), "planned worker absent from live TENSIX range");
            const auto virt = dev->worker_core_from_logical_core(logical);
            need(translated.emplace(virt.x, virt.y).second && dev->logical_core_from_worker_core(virt) == logical,
                 "invalid live logical/translated worker mapping");
        }
        std::cout << "live grid verified: 11x10 (110 distinct TENSIX workers; 110+50 down waves)\n";
        work = full_expert::build(*dev, kernels);
        need(work.stages.size() == 5, "expected five expert workloads");
        for (size_t i = 0; i < raw.size(); ++i) raw[i].resize(stages[i].width * tile / 2);
        std::cout << "expert: five workloads constructed (HiFi4, FP32 destination, BF16 stage boundaries)\n";
    }
    void submit() {
        auto& q = dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q, work.x, fixture.x, true);
        d::EnqueueWriteMeshBuffer(q, work.g, fixture.gate, true);
        d::EnqueueWriteMeshBuffer(q, work.u, fixture.up, true);
        d::EnqueueWriteMeshBuffer(q, work.down, fixture.down, true);
        for (auto& stage : work.stages) d::EnqueueMeshWorkload(q, *stage, false);
        std::cout << "expert: all five workloads enqueued\n";
        std::array buffers{work.gate_out, work.up_out, work.hidden, work.out};
        for (size_t i = 0; i < raw.size(); ++i) d::EnqueueReadMeshBuffer(q, raw[i], buffers[i], true);
        std::cout << "expert: packed intermediate and final readbacks completed\n";
    }
    void drain() {
        d::Finish(dev->mesh_command_queue());
        std::cout << "expert: queue drained\n";
    }
    void release_work() noexcept {
        // Destruction in reverse declaration order (workloads first, then buffers).
        auto releasing = std::exchange(work, full_expert::Work{});
        (void)releasing;
    }
    bool close() {
        const bool closed = dev->close();
        std::cout << "mesh close returned " << closed << '\n';
        return closed;
    }
    [[noreturn]] void fatal_close_failure(std::exception_ptr failure) noexcept {
        try { std::rethrow_exception(failure); }
        catch (const std::exception& e) { std::cerr << "mesh close failed; exiting without wrapper teardown: " << e.what() << '\n'; }
        catch (...) { std::cerr << "mesh close failed with unknown exception; exiting without wrapper teardown\n"; }
        std::_Exit(1); // Do not retry, destroy pending resources, or claim clean teardown.
    }
    void release_wrapper() noexcept {
        dev.reset();
        std::cout << "expert: mesh wrapper released\n";
    }
};
#endif

void run_self_tests();
int run_offline(const Fixture&, const fs::path&, const fs::path&, unsigned);
} // namespace expert
#include "offline.hpp"

int main(int argc, char** argv) {
    using namespace expert;
    std::cout << std::unitbuf;
    try {
        if (argc == 2 && std::string_view(argv[1]) == "--self-test") {
            core_dump_guard();
            run_self_tests();
            return 0;
        }
        const bool offline = argc == 7 && std::string_view(argv[5]) == "--offline";
        const bool physical = argc == 6 && std::string_view(argv[5]) == "--physical-authorized";
        if (!offline && !physical) {
            std::cerr << "usage: expert_host ROWS /absolute/fixture /absolute/kernels 11x10 "
                         "{--offline /absolute/cpu-readback-dir | --physical-authorized}\n"
                         "   or: expert_host --self-test\n";
            return 2;
        }
#ifndef EXPERT_ENABLE_PHYSICAL
        if (physical) { std::cerr << "physical execution disabled in offline build\n"; return 2; }
#endif
        core_dump_guard();
        const auto rows = rows_arg(argv[1]);
        const fs::path fixture = argv[2], kernels = argv[3];
        need(fixture.is_absolute() && kernels.is_absolute(), "fixture and kernel paths must be absolute");
        need(std::string_view(argv[4]) == "11x10", "requires approved grid 11x10");
        verify_plan();
        verify_kernels(kernels);
        auto f = load(fixture, rows);
        if (offline) return run_offline(f, fixture, argv[6], rows);
#ifdef EXPERT_ENABLE_PHYSICAL
        MetalBackend b{gated_chip(), f, kernels.string()};
        run_session(b);
        const bool ok = compare(b.raw, f, rows);
        std::cout << "expert: packed comparisons " << (ok ? "passed" : "failed") << " rows=" << rows << '\n';
        return ok ? 0 : 1;
#else
        return 2;
#endif
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
    catch (...) { std::cerr << "unknown expert host error\n"; return 1; }
}
