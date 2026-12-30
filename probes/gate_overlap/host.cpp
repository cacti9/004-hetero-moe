#include "../gate_m8/oracle.cpp"
#include "kernels/protocol.hpp"
#include <array>
#include <fstream>
#include "../expert_host/lifecycle.hpp"
#include <sys/prctl.h>
#include <sys/resource.h>
#include <cstdlib>
#include <iostream>
#include <string_view>
#include <utility>

#ifdef GATE_OVERLAP_PHYSICAL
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
constexpr std::string_view mount_token = "T069-one-node-checked";

bool env_is(const char* name, std::string_view expected) {
    auto p = std::getenv(name);
    return p && std::string_view(p) == expected;
}
void physical_environment() {
    need(env_is("GATE_OVERLAP_NAMESPACE", mount_token) && env_is("TT_VISIBLE_DEVICES", bdf) &&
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
    if (a == "k512") return {.kt = 16, .nt = 1};
    if (a == "k5120") return long_gate;
    throw std::runtime_error("unsupported K case");
}
unsigned rows_arg(std::string_view a) {
    if (a == "1" || a == "8") return a[0] - '0';
    throw std::runtime_error("unsupported rows");
}

constexpr std::array arm_names{"g4d4", "g4d8", "g8d8"};
struct Case {
    Shape shape;
    unsigned rows;
    Words a, weights;
    std::vector<float> oracle;
};

Case fixtures_for(const fs::path& path, Shape shape, unsigned rows) {
    if (shape.kt == full_kt) {
        auto f = load_fixture(path, long_gate, rows);
        return {shape, rows, std::move(f.a8), std::move(f.weights), std::move(f.oracle)};
    }
    need(shape.kt == 16 && shape.nt == 1 && (rows == 1 || rows == 8), "unsupported preliminary case");
    const auto input = read_exact(path / ("input-r" + std::to_string(rows) + ".bf16"), full_kt * bf16_page(32));
    const auto packed = read_exact(path / "gate.bfp2", full_kt * full_nt * weight_page);
    Halves a(shape.kt * full_elems);
    Bytes b(shape.kt * weight_page);
    Words words_b(b.size() / 4);
    for (unsigned k = 0; k < shape.kt; ++k) {
        // Select the first output tile from each successive original K row.
        const auto first = packed.begin() + k * full_nt * weight_page;
        std::copy_n(first, weight_page, b.begin() + k * weight_page);
        for (unsigned i = 0; i < full_elems; ++i) {
            const auto v = u16(input.data() + 2 * (k * full_elems + i));
            need(finite_bf16(v) && (i / width < rows || zero_bf16(v)), "invalid prefix input BF16 or padding");
            a[k * full_elems + i] = v;
        }
    }
    for (size_t i = 0; i < words_b.size(); ++i) words_b[i] = u32(b.data() + i * 4);
    Fixture ref{shape, rows, {}, {}, {}, {}};
    auto tiled = pack(a, 8);
    auto back = unpack(tiled, 8, shape.kt);
    for (unsigned r = 0; r < 8; ++r)
        for (unsigned k = 0; k < shape.k(); ++k)
            need(back[r * shape.k() + k] == a[(k / 32) * full_elems + r * 32 + k % 32], "preliminary input roundtrip failed");
    return {shape, rows, std::move(tiled), std::move(words_b), cpu_projection(ref, a, b)};
}

void validate_words(const Case& f, const std::array<Words, 3>& outputs) {
    const auto expected_words = f.shape.nt * gate_overlap::a_page / 4;
    for (unsigned arm = 0; arm < outputs.size(); ++arm) {
        const auto& words = outputs[arm];
        need(words.size() == expected_words, "wrong readback length");
        const auto label = std::string(arm_names[arm]) + " vs packed oracle";
        check_metrics(unpack(words, 8, f.shape.nt), f.oracle, f.shape.n(), f.rows, label.c_str());
        if (arm != 0) {
            for (size_t p = 0; p < words.size() * 2; ++p) {
                auto l = half(words, p), r = half(outputs[0], p);
                need(l == r, "reader arms are not bit-exact");
            }
        }
    }
}

void cpu_self_test(const fs::path& path) {
    for (auto s : {shape_arg("k512"), shape_arg("k5120")}) for (unsigned rows : {1u, 8u}) {
        auto f = fixtures_for(path, s, rows);
        need(f.weights.size() == s.kt * s.nt * 80 && f.a.size() == s.kt * 128, "unexpected fixture vector sizes");
        if (s.kt == 16) {
            auto full = fixtures_for(path, long_gate, rows);
            // Compare deliberately independent short-case accumulation against the same strided pages in the full fixture.
            auto a = unpack(full.a, 8, full_kt);
            for (unsigned r = 0; r < rows; ++r) for (unsigned n = 0; n < 32; ++n) {
                double expected = 0;
                for (unsigned k = 0; k < s.k(); ++k) {
                    const auto idx = (2 * ((k % 32) / 16) + n / 16) * 256 + (k % 16) * 16 + n % 16;
                    const auto p = (k / 32) * full_nt * weight_page;
                    auto e = uint8_t(half(full.weights, (p + idx / 16) / 2) >> (8 * ((p + idx / 16) % 2)));
                    auto d = p + 64 + idx / 4;
                    auto c = (half(full.weights, d / 2) >> (8 * (d % 2) + 2 * (idx % 4))) & 3u;
                    expected += bf16_float(a[r * long_gate.k() + k]) * (c ? std::ldexp(c == 1 ? 1. : -1., int(e) - 127) : 0.);
                }
                need(f.oracle[r*32 + n] == float(expected), "strided full-fixture prefix oracle mismatch");
            }
            for (unsigned k = 0; k < s.kt; ++k)
                need(std::equal(f.weights.begin()+k*80, f.weights.begin()+(k+1)*80,
                                full.weights.begin()+k*full_nt*80), "prefix uses wrong weight page");
        }
        Fixture rounded{s,rows,{}, {}, {}, f.oracle};
        auto good = simulated_output(rounded, 8);
        std::array<Words, 3> output{good, good, good};
        validate_words(f, output);
        output[1][0] ^= 1u; // within the broad packed-oracle tolerance, but not exact peer parity
        try { validate_words(f, output); }
        catch (const std::runtime_error& e) {
            need(std::string_view(e.what()) == "reader arms are not bit-exact", "wrong negative failure");
            continue;
        }
        throw std::runtime_error("exact peer mismatch accepted");
    }
    std::cout << "four CPU fixture/oracle sets and four exact-parity refusals passed\n";
}

#ifdef GATE_OVERLAP_PHYSICAL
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

std::vector<CoreCoord> case_owners(Shape s) {
    if (s.kt == 16 && s.nt == 1) return {CoreCoord(0, 0)};
    return owners(s);
}
Work build_arm(d::MeshDevice& dev, Shape s, unsigned arm, const fs::path& kernels, const Buffer& a, const Buffer& b) {
    need(arm < 3 && (s.kt == 16 || s.kt == 160) && s.kt % 8 == 0, "bad reader arm or group tail");
    const auto cores = case_owners(s);
    const auto all = core_set(cores);
    Work w{a, b, alloc(dev, s.nt, gate_overlap::a_page), nullptr};
    auto p = CreateProgram(dev);
    for (auto entry : bindings(8)) {
        auto cfg = config(entry);
        const auto capacity = entry.index == CBIndex::c_16 ? 1u : (arm == 0 ? gate_overlap::depth<0> : gate_overlap::depth<1>);
        cfg.set_total_size(capacity * entry.page);
        need(cfg.total_size() == capacity * entry.page && cfg.page_sizes()[entry.index] == entry.page,
             "CB depth/page mismatch");
        CreateCircularBuffer(p, all, cfg);
    }
    std::vector<uint32_t> ra, wa;
    TensorAccessorArgs(*a).append_to(ra); TensorAccessorArgs(*b).append_to(ra); ra.push_back(arm);
    TensorAccessorArgs(*w.c).append_to(wa);
    const auto reader = CreateKernel(p, (kernels/(std::string("reader_")+arm_names[arm]+".cpp")).string(), all,
        DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
    const auto writer = CreateKernel(p, (kernels/"writer.cpp").string(), all,
        DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
    CreateKernel(p, (kernels/(std::string("compute_")+arm_names[arm]+".cpp")).string(), all,
        ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true,.compile_args={s.kt,arm}});
    for (unsigned n=0; n<s.nt; ++n) {
        SetRuntimeArgs(p, reader, cores[n], {addr(a),addr(b),n,s.kt,s.nt});
        SetRuntimeArgs(p, writer, cores[n], {addr(w.c),n});
    }
    w.launch=std::make_unique<d::MeshWorkload>();
    w.launch->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p));
    return w;
}
struct Backend {
    ChipId id;
    const Case& f;
    const fs::path kernels;
    std::shared_ptr<d::MeshDevice> dev{};
    Buffer input, weights;
    std::array<Work, 3> work{};
    std::array<Words, 3> raw;

    void open() { dev=d::MeshDevice::create_unit_mesh(id); need(bool(dev), "unit mesh open returned null"); }
    bool has_device() const noexcept { return bool(dev); }
    void build() {
        need(dev->arch() == tt::ARCH::BLACKHOLE && dev->shape() == d::MeshShape(1,1) &&
             dev->compute_with_storage_grid_size() == CoreCoord(11,10), "live grid or architecture mismatch");
        const auto& ids = dev->get_sub_device_ids();
        need(ids.size() == 1, "expected one sub-device");
        const auto available = dev->worker_cores(HalProgrammableCoreType::TENSIX, ids.front());
        need(available.num_cores() == 110 && dev->num_worker_cores(HalProgrammableCoreType::TENSIX, ids.front()) == 110,
             "expected 110 TENSIX workers");
        std::set<std::pair<unsigned,unsigned>> mapped;
        for (const auto& c : case_owners(f.shape)) {
            need(available.contains(c), "planned worker unavailable");
            const auto vc=dev->worker_core_from_logical_core(c);
            need(mapped.emplace(vc.x,vc.y).second && dev->logical_core_from_worker_core(vc)==c, "bad live core mapping");
        }
        std::cout << "live grid verified: 11x10 (110 TENSIX; assigned=" << mapped.size() << ")\n";
        input=alloc(*dev,f.shape.kt,gate_overlap::a_page);
        weights=alloc(*dev,f.shape.kt*f.shape.nt,weight_page);
        for (unsigned arm=0; arm<3; ++arm) {
            work[arm]=build_arm(*dev,f.shape,arm,kernels,input,weights);
            raw[arm].resize(f.shape.nt*gate_overlap::a_page/4);
        }
        std::cout << "gate overlap workloads built K=" << f.shape.k() << " rows=" << f.rows
                  << " M8 BFP2_B HiFi4 FP32 g4d4/g4d8/g8d8 group-pages=4/4/8 CB-pages=4/8/8\n";
    }
    void poison(d::MeshCommandQueue& q) {
        for (unsigned arm=0; arm<3; ++arm) {
            std::fill(raw[arm].begin(),raw[arm].end(),0x7fc17fc1u);
            d::EnqueueWriteMeshBuffer(q,work[arm].c,raw[arm],true);
        }
    }
    void validate(d::MeshCommandQueue& q,const char* phase) {
        for (unsigned arm=0; arm<3; ++arm) {
            d::EnqueueReadMeshBuffer(q,raw[arm],work[arm].c,true);
            const auto name=std::string(phase)+"-"+arm_names[arm]+".bf16";
            save_readback(name.c_str(),raw[arm]);
        }
        std::cout << "gate overlap " << phase << " readbacks complete bytes_per_arm=" << raw[0].size()*4 << '\n';
        validate_words(f,raw);
        std::cout << "gate overlap " << phase << " oracle PASS all-arms bit-parity=1 nonfinite=0 padding_nonzero=0\n";
    }
    void submit() {
        auto& q=dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q,input,f.a,true);
        d::EnqueueWriteMeshBuffer(q,weights,f.weights,true);
        poison(q);
        std::array<long long,3> first{};
        for (unsigned arm=0; arm<3; ++arm) first[arm]=measure(q,work[arm]);
        validate(q,"pre");
        for (unsigned i=0;i<10;++i) for (auto& w : work) measure(q,w);
        constexpr unsigned samples=200;
        constexpr unsigned order[6][3]={{0,1,2},{2,1,0},{1,2,0},{0,2,1},{2,0,1},{1,0,2}};
        std::array<std::array<long long,samples>,3> times{};
        for (unsigned i=0;i<samples;++i) {
            if (i == samples - 1) poison(q); // outside both clocks; force fresh output in the final measured dispatch
            for (unsigned arm : order[i%6]) times[arm][i]=measure(q,work[arm]);
        }
        validate(q,"post");
        std::ofstream trace("paired-ns.csv");
        trace.exceptions(std::ios::badbit | std::ios::failbit);
        trace << "trial,g4d4,g4d8,g8d8\n";
        for (unsigned i=0;i<samples;++i) trace << i << ',' << times[0][i] << ',' << times[1][i] << ',' << times[2][i] << '\n';
        trace.close();
        for (unsigned arm=0;arm<3;++arm) {
            auto& t=times[arm]; std::sort(t.begin(),t.end());
            std::cout << arm_names[arm] << " first_ns=" << first[arm] << " warmups=10 samples=200 p50_ns=" << t[99]
                      << " p95_ns=" << t[189] << " p99_ns=" << t[197] << '\n';
        }
    }
    void drain() { d::Finish(dev->mesh_command_queue()); std::cout << "gate overlap queue drained\n"; }
    void release_work() noexcept {
        auto saved_input=std::exchange(input,Buffer{});
        auto saved_weights=std::exchange(weights,Buffer{});
        auto saved_works=std::exchange(work,decltype(work){});
    }
    bool close() { const auto ok=dev->close(); std::cout << "mesh close returned " << ok << '\n'; return ok; }
    [[noreturn]] void fatal_close_failure(std::exception_ptr) noexcept {
        std::cerr << "gate overlap close failed; exiting without wrapper teardown\n";
        std::_Exit(1);
    }
    void release_wrapper() noexcept { dev.reset(); std::cout << "gate overlap mesh wrapper released\n"; }
};
#endif
} // namespace gate_m8

int main(int argc, char** argv) {
    using namespace gate_m8;
    std::cout << std::unitbuf;
    if (argc==3 && std::string_view(argv[1])=="--offline-check") {
#ifndef GATE_OVERLAP_PHYSICAL
        try { cpu_self_test(fs::path(argv[2])); return 0; }
        catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
#else
        return 2;
#endif
    }
    if (argc != 7 || std::string_view(argv[5]) != "11x10" || std::string_view(argv[6]) != "--physical-authorized") {
        std::cerr << "usage: gate_overlap_physical {k512|k5120} ROWS T022_FIXTURES T069_KERNELS 11x10 --physical-authorized\n";
        return 2;
    }
#ifndef GATE_OVERLAP_PHYSICAL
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
        for (auto s : {"reader_g4d4.cpp", "reader_g4d8.cpp", "reader_g8d8.cpp", "reader_impl.hpp",
                       "compute_g4d4.cpp", "compute_g4d8.cpp", "compute_g8d8.cpp", "compute_impl.hpp",
                       "protocol.hpp", "writer.cpp"})
            need(fs::is_regular_file(kernels / s) && !fs::is_symlink(kernels / s), "missing or linked kernel source");
        auto f = fixtures_for(fixtures, shape, rows);
        Backend b{gated_chip(), f, kernels};
        expert::run_session(b);
        std::cout << "gate overlap case complete K=" << shape.k() << " rows=" << rows << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "gate overlap refused: " << e.what() << '\n';
        return 1;
    }
#endif
}
