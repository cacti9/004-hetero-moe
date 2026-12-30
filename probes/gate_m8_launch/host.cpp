#include "../gate_m8/gate.hpp"
#include "../expert_host/lifecycle.hpp"
#include <sys/prctl.h>
#include <sys/resource.h>
#include <cstdlib>
#include <iostream>
#include <string_view>

#ifdef GATE_M8_PHYSICAL
// Reuse the actual T059 factory and enqueue/Finish timer without changing the frozen source.
#include "../gate_m8/device.cpp"
#include <tt-metalium/discovery/cluster.hpp>
#include <tt-umd/cluster_descriptor.hpp>
#include <bit>
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#include <utility>
#endif

namespace gate_m8 {
namespace fs = std::filesystem;
constexpr std::string_view bdf = "0000:19:00.0";
constexpr std::string_view mount_token = "T060-one-node-checked";

bool env_is(const char* name, std::string_view expected) {
    auto p = std::getenv(name);
    return p && std::string_view(p) == expected;
}
void physical_environment() {
    need(env_is("GATE_M8_NAMESPACE", mount_token) && env_is("TT_VISIBLE_DEVICES", bdf) &&
         env_is("TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES", "0") && env_is("CUDA_VISIBLE_DEVICES", "") &&
         !std::getenv("TT_METAL_SIMULATOR") && !std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH") &&
         !std::getenv("TT_METAL_EMULE_MODE") && !std::getenv("TT_METAL_SLOW_DISPATCH_MODE"),
         "physical environment requires mount wrapper, reserved BDF, DRAM cores off, fast dispatch and no simulation");
}
void suppress_dumps() {
    rlimit r{0, 0};
    need(setrlimit(RLIMIT_CORE, &r) == 0 && prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) == 0 &&
         getrlimit(RLIMIT_CORE, &r) == 0 && r.rlim_cur == 0 && r.rlim_max == 0 &&
         prctl(PR_GET_DUMPABLE, 0L, 0L, 0L, 0L) == 0, "core dump suppression failed");
    std::cout << "RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0\n";
}
Shape shape_arg(std::string_view a) {
    if (a == "k32") return short_gate;
    if (a == "k5120") return long_gate;
    throw std::runtime_error("unsupported K case");
}
unsigned rows_arg(std::string_view a) {
    if (a == "1" || a == "2" || a == "4" || a == "8") return a[0] - '0';
    throw std::runtime_error("unsupported rows");
}

#ifdef GATE_M8_PHYSICAL
using tt::tt_metal::GetNumAvailableDevices;
using tt::tt_metal::GetNumPCIeDevices;
using tt::tt_metal::SerializeClusterDescriptor;

ChipId gated_chip() {
    std::cout << "begin physical discovery (TT_VISIBLE_DEVICES=" << bdf << ")\n";
    need(GetNumAvailableDevices() == 1 && GetNumPCIeDevices() == 1, "expected exactly one available PCIe device");
    const auto path = SerializeClusterDescriptor();
    auto desc = tt::umd::ClusterDescriptor::create_from_yaml(path);
    need(bool(desc), "missing cluster descriptor");
    const auto& bdfs = desc->get_chip_pci_bdfs();
    const auto& mmio = desc->get_chips_with_mmio();
    need(desc->get_arch() == tt::ARCH::BLACKHOLE && desc->get_number_of_chips() == 1 &&
         bdfs.size() == 1 && mmio.size() == 1 && bdfs.begin()->first == 0 && bdfs.begin()->second == bdf &&
         mmio.begin()->first == 0 && mmio.begin()->second == 1, "unexpected Blackhole descriptor, BDF or MMIO mapping");
    std::cout << "descriptor=" << path << " logical=0 BDF=" << bdf << " physical=1\n";
    return 0;
}

void save_readback(const char* name, const Words& v) {
    static_assert(std::endian::native == std::endian::little);
    const int fd = ::open(name, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600);
    need(fd >= 0, "cannot exclusively create raw readback");
    size_t n = v.size() * sizeof(v[0]);
    auto p = reinterpret_cast<const char*>(v.data());
    bool ok = true;
    while (n != 0) {
        const auto written = ::write(fd, p, n);
        if (written < 0 && errno == EINTR) continue;
        if (written <= 0) { ok = false; break; }
        p += written; n -= written;
    }
    const int closed = ::close(fd);
    need(ok && closed == 0, "raw readback write/close failed");
}

struct Backend {
    ChipId id;
    const Fixture& f;
    const fs::path kernels;
    std::shared_ptr<d::MeshDevice> dev{};
    Buffer weights;
    Work m32{}, m8{};
    Words o32, o8;  // retained through Finish/close even if a read enqueue throws

    void open() { dev = d::MeshDevice::create_unit_mesh(id); need(bool(dev), "unit mesh open returned null"); }
    bool has_device() const noexcept { return bool(dev); }
    void build() {
        need(dev->arch() == tt::ARCH::BLACKHOLE && dev->shape() == d::MeshShape(1, 1) &&
             dev->compute_with_storage_grid_size() == CoreCoord(11, 10), "live grid or architecture mismatch");
        const auto& ids = dev->get_sub_device_ids();
        need(ids.size() == 1, "expected one sub-device");
        const auto available = dev->worker_cores(HalProgrammableCoreType::TENSIX, ids.front());
        need(available.num_cores() == 110 && dev->num_worker_cores(HalProgrammableCoreType::TENSIX, ids.front()) == 110,
             "expected 110 TENSIX workers");
        std::set<std::pair<unsigned, unsigned>> mapped;
        for (const auto& c : owners(f.shape)) {
            need(available.contains(c), "planned worker is unavailable");
            const auto vc = dev->worker_core_from_logical_core(c);
            need(mapped.emplace(vc.x, vc.y).second && dev->logical_core_from_worker_core(vc) == c, "bad live core mapping");
        }
        std::cout << "live grid verified: 11x10 (110 TENSIX; assigned=" << mapped.size() << ")\n";
        weights = alloc(*dev, f.shape.kt * f.shape.nt, weight_page);
        m32 = gate_m8::build(*dev, f.shape, 32, weights, kernels);
        m8 = gate_m8::build(*dev, f.shape, 8, weights, kernels);
        o32.resize(f.shape.nt * bf16_page(32) / 4);
        o8.resize(f.shape.nt * bf16_page(8) / 4);
        std::cout << "M8 gate workloads built: K=" << f.shape.k() << " rows=" << f.rows
                  << " M32/M8 BFP2_B HiFi4 FP32 two-read-barriers\n";
    }
    void validate(d::MeshCommandQueue& q, bool first) {
        d::EnqueueReadMeshBuffer(q, o32, m32.c, true);
        d::EnqueueReadMeshBuffer(q, o8, m8.c, true);
        const char* phase = first ? "pre" : "post";
        std::cout << "M8 gate " << phase << " readbacks complete M32_bytes=" << o32.size() * 4
                  << " M8_bytes=" << o8.size() * 4 << '\n';
        save_readback(first ? "pre-m32.bf16" : "post-m32.bf16", o32);
        save_readback(first ? "pre-m8.bf16" : "post-m8.bf16", o8);
        check_outputs(f, o32, o8);
        std::cout << "M8 gate " << phase << " oracle PASS M32/M8 nonfinite=0 padding_nonzero=0\n";
    }
    void submit() {
        auto& q = dev->mesh_command_queue();
        static const auto sample_count = 200u;
        d::EnqueueWriteMeshBuffer(q, weights, f.weights, true);
        d::EnqueueWriteMeshBuffer(q, m32.a, f.a32, true);
        d::EnqueueWriteMeshBuffer(q, m8.a, f.a8, true);
        std::fill(o32.begin(), o32.end(), 0x7fc17fc1u);
        std::fill(o8.begin(), o8.end(), 0x7fc17fc1u);
        d::EnqueueWriteMeshBuffer(q, m32.c, o32, true);
        d::EnqueueWriteMeshBuffer(q, m8.c, o8, true);
        const auto first32 = measure(q, m32), first8 = measure(q, m8);
        validate(q, true);
        for (unsigned i = 0; i < 10; ++i) { measure(q, m32); measure(q, m8); }
        std::array<long long, sample_count> samples32{}, samples8{};
        for (unsigned i = 0; i < sample_count; ++i) {
            if (i % 2 == 0) { samples32[i] = measure(q, m32); samples8[i] = measure(q, m8); }
            else { samples8[i] = measure(q, m8); samples32[i] = measure(q, m32); }
        }
        validate(q, false);
        auto publish = [](auto& s, unsigned m, long long first) {
            std::sort(s.begin(), s.end());
            std::cout << "M" << m << " first_ns=" << first << " warmups=10 samples=200 p50_ns=" << s[99]
                      << " p95_ns=" << s[189] << " p99_ns=" << s[197] << '\n';
        };
        publish(samples32, 32, first32); publish(samples8, 8, first8);
    }
    void drain() { d::Finish(dev->mesh_command_queue()); std::cout << "M8 gate queue drained\n"; }
    void release_work() noexcept {
        auto saved_weights = std::exchange(weights, Buffer{});
        auto saved32 = std::exchange(m32, Work{});
        auto saved8 = std::exchange(m8, Work{});
        // Destruction of each Work releases its MeshWorkload before its buffers.
    }
    bool close() {
        const auto ok = dev->close(); std::cout << "mesh close returned " << ok << '\n'; return ok;
    }
    [[noreturn]] void fatal_close_failure(std::exception_ptr) noexcept {
        std::cerr << "M8 gate close failed; exiting without wrapper teardown\n";
        std::_Exit(1);
    }
    void release_wrapper() noexcept { dev.reset(); std::cout << "M8 gate mesh wrapper released\n"; }
};
#endif
} // namespace gate_m8

int main(int argc, char** argv) {
    using namespace gate_m8;
    std::cout << std::unitbuf;
    if (argc != 7 || std::string_view(argv[5]) != "11x10" || std::string_view(argv[6]) != "--physical-authorized") {
        std::cerr << "usage: gate_m8_physical {k32|k5120} ROWS T022_FIXTURES T059_KERNELS 11x10 --physical-authorized\n";
        return 2;
    }
#ifndef GATE_M8_PHYSICAL
    std::cerr << "physical execution disabled in offline build\n";
    return 2;
#else
    try {
        physical_environment();
        suppress_dumps();
        const auto shape = shape_arg(argv[1]);
        const auto rows = rows_arg(argv[2]);
        const fs::path fixtures(argv[3]), kernels(argv[4]);
        need(fixtures.is_absolute() && kernels.is_absolute() && fs::canonical(fixtures) == fixtures &&
             fs::canonical(kernels) == kernels, "fixture and kernel paths must be absolute and canonical");
        for (auto s : {"reader.cpp", "compute.cpp", "writer.cpp"})
            need(fs::is_regular_file(kernels / s) && !fs::is_symlink(kernels / s), "missing or linked kernel source");
        auto f = load_fixture(fixtures, shape, rows);
        Backend b{gated_chip(), f, kernels};
        expert::run_session(b);
        std::cout << "M8 gate case complete K=" << shape.k() << " rows=" << rows << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "M8 gate refused: " << e.what() << '\n';
        return 1;
    }
#endif
}
