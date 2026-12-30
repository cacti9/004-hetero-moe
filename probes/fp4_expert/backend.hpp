#pragma once
// T087 live-device identity, grid-independent lifecycle and upload checks.
#include "fixture.hpp"
#ifdef EXPERT_ENABLE_PHYSICAL
#include "common.hpp"
#include "../expert_host/lifecycle.hpp"
#include <tt-metalium/data_formats/bfloat16.hpp>
#include <tt-metalium/data_formats/tilize_utils.hpp>
#endif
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

#ifdef EXPERT_ENABLE_PHYSICAL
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

} // namespace expert
