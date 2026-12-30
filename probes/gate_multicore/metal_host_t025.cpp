// SPDX-License-Identifier: Apache-2.0
// T025 corrected multicore gate projection host (BF16 x BFP2_B, 72 cores, FP32 dest acc).
// Offline build compiles the complete program factory without physical dispatch.
// Physical execution requires compiling with -DT025_ENABLE_PHYSICAL=1 AND --physical-authorized.
#include <tt-metalium/workload/legacy/host_api.hpp>
#include <tt-metalium/execution/distributed.hpp>
#include <tt-metalium/discovery/cluster.hpp>
#include <tt-umd/cluster_descriptor.hpp>
#include <tt-metalium/mesh/legacy/device.hpp>
#include <tt-metalium/workload/legacy/tensor_accessor_args.hpp>
#include <tt-metalium/data_formats/bfloat16.hpp>
#include <tt-metalium/data_formats/tilize_utils.hpp>
#include <tt_stl/span.hpp>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <algorithm>
#include <bit>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

using namespace tt;
using namespace tt::tt_metal;

namespace {

constexpr uint32_t KT = 160;
constexpr uint32_t NT = 72;
constexpr uint32_t TILE = 1024;
constexpr double MAX_REL_L2 = 0.10;
constexpr double MAX_ABS_ERR = 0.75;
constexpr std::string_view TARGET_BDF = "0000:19:00.0";

void require(bool ok, const char* msg) {
    if (!ok) throw std::runtime_error(msg);
}

void require_str(bool ok, const std::string& msg) {
    if (!ok) throw std::runtime_error(msg);
}

std::vector<uint8_t> read_bytes(const std::filesystem::path& p, size_t n) {
    std::ifstream f(p, std::ios::binary | std::ios::ate);
    require_str(bool(f) && f.tellg() == std::streamoff(n),
                "wrong fixture size or missing file: " + p.string());
    f.seekg(0);
    std::vector<uint8_t> b(n);
    f.read(reinterpret_cast<char*>(b.data()), std::streamsize(n));
    require_str(bool(f), "fixture short read: " + p.string());
    return b;
}

std::vector<uint32_t> bytes_to_u32(const std::vector<uint8_t>& v) {
    require(v.size() % 4 == 0, "unaligned byte length");
    std::vector<uint32_t> w(v.size() / 4, 0);
    for (size_t i = 0; i < w.size(); ++i) {
        for (unsigned j = 0; j < 4; ++j) {
            w[i] |= uint32_t(v[4 * i + j]) << (8 * j);
        }
    }
    return w;
}

uint16_t read_u16_le(const uint8_t* p) {
    return uint16_t(p[0]) | uint16_t(uint16_t(p[1]) << 8);
}

void disable_core_dumps() {
    rlimit lim{0, 0};
    require(!setrlimit(RLIMIT_CORE, &lim) &&
                !prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) &&
                !getrlimit(RLIMIT_CORE, &lim) &&
                lim.rlim_cur == 0 && lim.rlim_max == 0 &&
                prctl(PR_GET_DUMPABLE, 0L, 0L, 0L, 0L) == 0,
            "core dump suppression failed");
    std::cout << "RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0\n";
}

ChipId validate_target(const umd::ClusterDescriptor& d) {
    const auto& b = d.get_chip_pci_bdfs();
    const auto& m = d.get_chips_with_mmio();
    require(d.get_arch() == tt::ARCH::BLACKHOLE &&
                d.get_number_of_chips() == 1 &&
                b.size() == 1 && m.size() == 1 &&
                b.begin()->second == TARGET_BDF &&
                m.contains(b.begin()->first),
            "descriptor does not contain exactly reserved Blackhole PCI BDF");
    return b.begin()->first;
}

uint32_t parse_strict_u32(std::string_view s, const char* msg) {
    require(!s.empty() && s.size() <= 4, msg);
    uint32_t val = 0;
    for (char ch : s) {
        require(std::isdigit(static_cast<unsigned char>(ch)) != 0, msg);
        val = val * 10u + uint32_t(ch - '0');
    }
    require(val > 0 && val <= 1024, msg);
    return val;
}

std::pair<uint32_t, uint32_t> parse_grid(std::string_view g) {
    const size_t x = g.find('x');
    require(x != std::string_view::npos && g.find('x', x + 1) == std::string_view::npos,
            "grid must be XxY");
    return {parse_strict_u32(g.substr(0, x), "invalid grid"),
            parse_strict_u32(g.substr(x + 1), "invalid grid")};
}

std::vector<CoreCoord> map_worker_cores(uint32_t gx, uint32_t gy) {
    require(gx > 0 && gy > 0 && uint64_t(gx) * uint64_t(gy) >= NT,
            "grid has fewer than 72 workers");
    std::vector<CoreCoord> v;
    v.reserve(NT);
    std::set<std::pair<uint32_t, uint32_t>> seen;
    for (uint32_t n = 0; n < NT; ++n) {
        const uint32_t x = n % gx;
        const uint32_t y = n / gx;
        require(x < gx && y < gy && seen.emplace(x, y).second, "bad worker mapping");
        v.emplace_back(x, y);
    }
    require(v.size() == NT, "incomplete worker mapping");
    return v;
}

CoreRangeSet build_worker_core_set(const std::vector<CoreCoord>& cs) {
    CoreRangeSet all(ttsl::Span<const CoreCoord>(cs.data(), cs.size()));
    require(all.num_cores() == NT, "bad core set");
    for (const auto& c : cs) {
        require(all.contains(c), "core set missing mapped worker");
    }
    return all;
}

// Decode packed BFP2_B pages (64 exponent bytes + 256 packed 2-bit code bytes per 32x32 page,
// already in Metalium face order) into face-ordered BF16 words packed two per uint32_t.
// Enforces the BFP2_B contract from probes/bfp2_host/run.py:
//   - code == 2 is reserved/invalid;
//   - exponent == 255 is non-finite/invalid;
//   - nonzero code (1 or 3) requires normal exponent in [1, 254];
//   - code == 0 with exponent == 0 is valid (zero group -> +0.0).
std::vector<uint32_t> decode_bfp2_control_words(const std::vector<uint8_t>& bv) {
    require(bv.size() % 320 == 0 && !bv.empty(), "invalid packed gate byte length");
    const size_t num_pages = bv.size() / 320;
    std::vector<uint32_t> control(num_pages * 512, 0);
    for (size_t page = 0; page < num_pages; ++page) {
        const uint8_t* p = bv.data() + page * 320;
        for (unsigned i = 0; i < TILE; ++i) {
            const unsigned e = p[i / 16];
            const unsigned code = (p[64 + i / 4] >> (2 * (i % 4))) & 3u;
            require(code != 2u, "invalid packed gate: reserved code 2");
            require(e != 255u, "invalid packed gate: non-finite exponent 255");
            require(code == 0u || (e >= 1u && e <= 254u),
                    "invalid packed gate: nonzero code with zero exponent");
            const uint16_t v = (code == 0u) ? uint16_t(0)
                                            : uint16_t((e << 7) | (code == 3u ? 0x8000u : 0u));
            control[page * 512 + i / 2] |= uint32_t(v) << (16u * (i % 2));
        }
    }
    return control;
}

struct Fixture {
    std::vector<uint32_t> a;
    std::vector<uint32_t> b;
    std::vector<uint32_t> control;
    std::vector<float> expected;
};

Fixture load_fixtures(const std::filesystem::path& dir, unsigned rows) {
    auto av = read_bytes(dir / ("input-r" + std::to_string(rows) + ".bf16"), KT * 2048);
    auto bv = read_bytes(dir / "gate.bfp2", KT * NT * 320);
    auto ev = read_bytes(dir / ("oracle-packed-r" + std::to_string(rows) + ".f32"), 32 * 2304 * 4);

    Fixture f;
    f.a.reserve(KT * 512);
    f.b = bytes_to_u32(bv);
    f.control = decode_bfp2_control_words(bv);
    f.expected.resize(32 * 2304);

    for (unsigned t = 0; t < KT; ++t) {
        std::vector<bfloat16> tile(TILE);
        for (unsigned i = 0; i < TILE; ++i) {
            const uint16_t v = read_u16_le(&av[2 * (t * TILE + i)]);
            require((v & 0x7f80u) != 0x7f80u, "nonfinite activation");
            if (i / 32 >= rows) {
                require((v & 0x7fffu) == 0u, "activation padding is nonzero");
            }
            tile[i] = std::bit_cast<bfloat16>(v);
        }
        auto face = tilize_nfaces(tile, 32, 32);
        require(face.size() == TILE, "bad tilize size");
        for (unsigned r = 0; r < 32; ++r) {
            for (unsigned c = 0; c < 32; ++c) {
                const unsigned pos = (2 * (r / 16) + c / 16) * 256 + (r % 16) * 16 + c % 16;
                require(std::bit_cast<uint16_t>(face[pos]) == std::bit_cast<uint16_t>(tile[r * 32 + c]),
                        "bad activation face order");
            }
        }
        for (unsigned i = 0; i < TILE; i += 2) {
            f.a.push_back(uint32_t(std::bit_cast<uint16_t>(face[i])) |
                          (uint32_t(std::bit_cast<uint16_t>(face[i + 1])) << 16));
        }
    }

    for (size_t i = 0; i < f.expected.size(); ++i) {
        const uint32_t bits = uint32_t(ev[4 * i]) |
                              (uint32_t(ev[4 * i + 1]) << 8) |
                              (uint32_t(ev[4 * i + 2]) << 16) |
                              (uint32_t(ev[4 * i + 3]) << 24);
        f.expected[i] = std::bit_cast<float>(bits);
        require(std::isfinite(f.expected[i]), "nonfinite oracle");
        if (i / 2304 >= rows) {
            require(f.expected[i] == 0.0f, "oracle padding nonzero");
        }
    }
    return f;
}

bool compare_output(const std::vector<bfloat16>& got,
                    const std::vector<float>& ref,
                    unsigned rows,
                    const char* label) {
    require(got.size() == ref.size() && ref.size() == 32u * 2304u, "comparator size mismatch");
    double err2 = 0.0;
    double ref2 = 0.0;
    double maxabs = 0.0;
    size_t nonfinite = 0;
    size_t padding = 0;
    for (size_t i = 0; i < ref.size(); ++i) {
        const double x = double(float(got[i]));
        const double y = double(ref[i]);
        if (!std::isfinite(x)) {
            ++nonfinite;
            continue;
        }
        if (i / 2304 >= rows) {
            if (x != 0.0) ++padding;
            continue;
        }
        const double d = x - y;
        err2 += d * d;
        ref2 += y * y;
        maxabs = std::max(maxabs, std::abs(d));
    }
    const double rel = ref2 > 0.0 ? std::sqrt(err2 / ref2) : (err2 > 0.0 ? INFINITY : 0.0);
    std::cout << label << " relative_l2=" << rel
              << " max_abs=" << maxabs
              << " nonfinite=" << nonfinite
              << " padding_nonzero=" << padding << '\n';
    return nonfinite == 0 && padding == 0 && rel <= MAX_REL_L2 && maxabs <= MAX_ABS_ERR;
}

// ============================================================================
// Resource-lifetime and exception-safety controllers (shared by physical & mock)
// ============================================================================

// Ensures queued work referencing stage resources is drained (best-effort, noexcept)
// BEFORE those resources are destroyed during either normal exit or stack unwinding.
template <typename DrainFn>
class StageDrainGuard {
public:
    StageDrainGuard(const char* label, DrainFn drain) noexcept
        : label_(label), drain_(std::move(drain)) {}
    StageDrainGuard(const StageDrainGuard&) = delete;
    StageDrainGuard& operator=(const StageDrainGuard&) = delete;

    void mark_queue_dirty() noexcept { queue_dirty_ = true; }
    void mark_drained() noexcept { drained_ = true; }

    ~StageDrainGuard() noexcept {
        if (queue_dirty_ && !drained_) {
            try {
                std::cout << label_ << ": draining queue during exception unwind\n";
                drain_();
                drained_ = true;
                std::cout << label_ << ": unwind queue drain complete\n";
            } catch (const std::exception& e) {
                std::cerr << label_ << ": unwind queue drain failed: " << e.what() << '\n';
            } catch (...) {
                std::cerr << label_ << ": unwind queue drain failed (unknown exception)\n";
            }
        }
    }

private:
    const char* label_;
    DrainFn drain_;
    bool queue_dirty_ = false;
    bool drained_ = false;
};

// Executes one stage with strict lifetime ordering:
//   construct/allocate -> upload -> enqueue -> readback -> drain -> release resources -> return.
// On any exception, StageDrainGuard drains (if queue_dirty) BEFORE StageResources releases.
template <typename Backend>
typename Backend::Output run_stage_lifecycle(Backend& backend, const char* label, bool mixed) {
    struct StageResources {
        Backend* backend = nullptr;
        const char* label = nullptr;
        typename Backend::Resources res{};
        bool released = false;

        void release_explicit() noexcept {
            if (!released) {
                released = true;
                backend->release_resources(res);
                std::cout << label << ": stage resources released\n";
            }
        }

        ~StageResources() noexcept {
            if (!released) {
                released = true;
                try {
                    backend->release_resources(res);
                    std::cout << label << ": stage resources released (unwind)\n";
                } catch (...) {
                    std::cerr << label << ": stage resource release threw during unwind\n";
                }
            }
        }
    };

    std::cout << "begin " << label << '\n';
    StageResources holder{&backend, label, {}, false};
    // Declared AFTER holder so ~StageDrainGuard() always runs BEFORE ~StageResources().
    StageDrainGuard drain_guard(label, [&backend]() { backend.drain_queue(); });

    backend.build_and_allocate(holder.res, label, mixed);
    drain_guard.mark_queue_dirty();
    backend.upload(holder.res, label, mixed);
    std::cout << label << ": upload complete\n";

    std::cout << label << ": enqueue workload (includes kernel JIT on cache miss)\n";
    backend.enqueue_workload(holder.res, label, mixed);
    std::cout << label << ": workload enqueue returned; reading output\n";

    auto raw_out = backend.readback(holder.res, label);
    std::cout << label << ": readback complete\n";

    backend.drain_queue();
    drain_guard.mark_drained();
    std::cout << label << ": queue drained\n";

    holder.release_explicit();
    return backend.postprocess(raw_out);
}

// Manages MeshDevice session lifetime:
//   open -> validate grid -> BF16 control -> (if pass) BFP2_B -> outer drain -> explicit close -> wrapper release.
// On exception after open: stage resources are already unwound/released, then best-effort close & wrapper release
// execute without throwing, preserving the original exception to the caller.
template <typename SessionBackend>
bool run_session_lifecycle(SessionBackend& session, uint32_t gx, uint32_t gy) {
    session.open_device();
    std::cout << "unit mesh open returned\n";

    bool pass = false;
    bool closed = false;
    bool outer_drained = false;

    try {
        session.verify_live_grid(gx, gy);

        auto control_out = run_stage_lifecycle(session, "BF16 control", false);
        pass = session.evaluate_output(control_out, "BF16 control");
        if (pass) {
            auto packed_out = run_stage_lifecycle(session, "BFP2_B", true);
            pass = session.evaluate_output(packed_out, "BFP2_B");
        } else {
            std::cout << "BF16 control failed; skipping BFP2_B\n";
        }

        session.drain_queue();
        outer_drained = true;
        std::cout << "queues drained; closing mesh\n";
    } catch (...) {
        if (!outer_drained) {
            try {
                session.drain_queue();
            } catch (const std::exception& e) {
                std::cerr << "exception outer drain failed: " << e.what() << '\n';
            } catch (...) {
                std::cerr << "exception outer drain failed (unknown exception)\n";
            }
        }
        try {
            closed = session.close_device();
            std::cout << "exception mesh close returned " << closed << '\n';
        } catch (const std::exception& e) {
            std::cerr << "exception mesh close failed: " << e.what() << '\n';
        } catch (...) {
            std::cerr << "exception mesh close failed (unknown exception)\n";
        }
        session.release_wrapper();
        std::cout << "mesh wrapper released after exception\n";
        throw;
    }

    closed = session.close_device();
    std::cout << "explicit mesh close returned " << closed << '\n';
    session.release_wrapper();
    std::cout << "mesh wrapper released; awaiting process exit\n";
    return pass && closed;
}

// ============================================================================
// Complete Metalium backend (always compiled & linked, even in offline builds)
// ============================================================================

struct MetalSessionBackend {
    using Output = std::vector<bfloat16>;
    struct Resources {
        std::shared_ptr<distributed::MeshBuffer> A;
        std::shared_ptr<distributed::MeshBuffer> B;
        std::shared_ptr<distributed::MeshBuffer> C;
        std::unique_ptr<distributed::MeshWorkload> workload;
    };

    ChipId chip_id = 0;
    const Fixture* fixture = nullptr;
    unsigned rows = 1;
    std::string kernels_dir;
    std::shared_ptr<distributed::MeshDevice> dev;

    [[gnu::used]] void open_device() {
        dev = distributed::MeshDevice::create_unit_mesh(chip_id);
        require(dev != nullptr, "create_unit_mesh returned null");
    }

    [[gnu::used]] void verify_live_grid(uint32_t gx, uint32_t gy) {
        const auto actual_grid = dev->compute_with_storage_grid_size();
        require_str(actual_grid.x == gx && actual_grid.y == gy,
                    "live grid differs from approved grid: got " +
                        std::to_string(actual_grid.x) + "x" + std::to_string(actual_grid.y) +
                        " expected " + std::to_string(gx) + "x" + std::to_string(gy));
        const auto cs = map_worker_cores(actual_grid.x, actual_grid.y);
        const auto all = build_worker_core_set(cs);
        std::cout << "live grid verified: " << actual_grid.x << "x" << actual_grid.y
                  << " (cores=" << all.num_cores() << ", ranges=" << all.ranges().size() << ")\n";
    }

    [[gnu::used]] void build_and_allocate(Resources& r, const char* label, bool mixed) {
        const auto grid = dev->compute_with_storage_grid_size();
        const auto cs = map_worker_cores(grid.x, grid.y);
        const auto all = build_worker_core_set(cs);

        auto range = distributed::MeshCoordinateRange(dev->shape());
        Program p = CreateProgram(*dev);

        auto alloc = [&](uint32_t size, uint32_t page) {
            return distributed::MeshBuffer::create(
                distributed::ReplicatedBufferConfig{.size = size},
                distributed::DeviceLocalBufferConfig{.page_size = page, .buffer_type = BufferType::DRAM},
                dev.get());
        };
        r.A = alloc(KT * 2048u, 2048u);
        r.B = alloc(KT * NT * (mixed ? 320u : 2048u), mixed ? 320u : 2048u);
        r.C = alloc(NT * 2048u, 2048u);

        auto cb = [&](uint32_t id, uint32_t size, DataFormat fmt) {
            CreateCircularBuffer(p, all, CircularBufferConfig(size, {{id, fmt}}).set_page_size(id, size));
        };
        cb(CBIndex::c_0, 2048u, DataFormat::Float16_b);
        cb(CBIndex::c_1, mixed ? 320u : 2048u, mixed ? DataFormat::Bfp2_b : DataFormat::Float16_b);
        cb(CBIndex::c_16, 2048u, DataFormat::Float16_b);

        std::vector<uint32_t> ra;
        TensorAccessorArgs(*r.A).append_to(ra);
        TensorAccessorArgs(*r.B).append_to(ra);
        auto reader = CreateKernel(
            p, kernels_dir + "/reader.cpp", all,
            DataMovementConfig{
                .processor = DataMovementProcessor::RISCV_1,
                .noc = NOC::RISCV_1_default,
                .compile_args = ra});

        std::vector<uint32_t> wa;
        TensorAccessorArgs(*r.C).append_to(wa);
        auto writer = CreateKernel(
            p, kernels_dir + "/writer.cpp", all,
            DataMovementConfig{
                .processor = DataMovementProcessor::RISCV_0,
                .noc = NOC::RISCV_0_default,
                .compile_args = wa});

        // T025 precision correction: enable FP32 destination accumulation (DST_ACCUM_MODE=true)
        // for both BF16 control and mixed BF16 x BFP2_B stages while preserving HiFi4 and BF16 output.
        CreateKernel(
            p, kernels_dir + "/compute.cpp", all,
            ComputeConfig{
                .math_fidelity = MathFidelity::HiFi4,
                .fp32_dest_acc_en = true,
                .compile_args = {1u, KT, 1u}});

        require(r.A->address() <= UINT32_MAX &&
                    r.B->address() <= UINT32_MAX &&
                    r.C->address() <= UINT32_MAX,
                "DRAM address exceeds uint32");

        for (uint32_t nt = 0; nt < NT; ++nt) {
            SetRuntimeArgs(p, reader, cs[nt], {uint32_t(r.A->address()), uint32_t(r.B->address()), nt});
            SetRuntimeArgs(p, writer, cs[nt], {uint32_t(r.C->address()), nt});
        }

        r.workload = std::make_unique<distributed::MeshWorkload>();
        r.workload->add_program(range, std::move(p));
        std::cout << label << ": program constructed (cores=" << all.num_cores()
                  << ", ranges=" << all.ranges().size()
                  << ", fp32_dest_acc_en=1, math_fidelity=HiFi4)\n";
    }

    [[gnu::used]] void upload(Resources& r, const char* /*label*/, bool mixed) {
        auto& cq = dev->mesh_command_queue();
        distributed::EnqueueWriteMeshBuffer(cq, r.A, fixture->a, true);
        distributed::EnqueueWriteMeshBuffer(cq, r.B, mixed ? fixture->b : fixture->control, true);
    }

    [[gnu::used]] void enqueue_workload(Resources& r, const char* /*label*/, bool /*mixed*/) {
        auto& cq = dev->mesh_command_queue();
        distributed::EnqueueMeshWorkload(cq, *r.workload, false);
    }

    [[gnu::used]] std::vector<uint32_t> readback(Resources& r, const char* /*label*/) {
        auto& cq = dev->mesh_command_queue();
        std::vector<uint32_t> out(NT * 512, 0);
        distributed::EnqueueReadMeshBuffer(cq, out, r.C, true);
        return out;
    }

    [[gnu::used]] void drain_queue() {
        distributed::Finish(dev->mesh_command_queue());
    }

    [[gnu::used]] void release_resources(Resources& r) noexcept {
        // Explicit deterministic order: workload first, then device buffers C, B, A.
        r.workload.reset();
        r.C.reset();
        r.B.reset();
        r.A.reset();
    }

    [[gnu::used]] Output postprocess(const std::vector<uint32_t>& out) {
        require(out.size() == NT * 512, "unexpected output word count");
        std::vector<bfloat16> logical(32u * 2304u);
        for (uint32_t nt = 0; nt < NT; ++nt) {
            std::vector<bfloat16> tile(TILE);
            for (unsigned i = 0; i < TILE; ++i) {
                tile[i] = std::bit_cast<bfloat16>(uint16_t(out[nt * 512 + i / 2] >> (16u * (i % 2))));
            }
            auto row = untilize_nfaces(tile, 32, 32);
            require(row.size() == TILE, "bad output untilize");
            for (unsigned r = 0; r < 32; ++r) {
                for (unsigned c = 0; c < 32; ++c) {
                    logical[r * 2304 + nt * 32 + c] = row[r * 32 + c];
                }
            }
        }
        return logical;
    }

    [[gnu::used]] bool evaluate_output(const Output& got, const char* label) {
        return compare_output(got, fixture->expected, rows, label);
    }

    [[gnu::used]] bool close_device() {
        return dev ? dev->close() : true;
    }

    [[gnu::used]] void release_wrapper() noexcept {
        dev.reset();
    }
};

// Keep full MetalSessionBackend instantiated in offline builds to guarantee compile/link coverage.
[[gnu::used]] bool instantiate_metal_backend_offline(MetalSessionBackend& s, uint32_t gx, uint32_t gy) {
    return run_session_lifecycle(s, gx, gy);
}

// ============================================================================
// Pure-host offline self-tests (decoder contract + mocked lifecycle/exceptions)
// ============================================================================

void run_decoder_self_tests() {
    // Valid zero group: e=0, code=0 must be accepted and decode to +0.0.
    {
        std::vector<uint8_t> zero_page(320, 0);
        auto out = decode_bfp2_control_words(zero_page);
        require(out.size() == 512, "zero page wrong word count");
        for (uint32_t w : out) require(w == 0u, "zero page decoded nonzero");
    }
    // Valid normal group: e=127 (+1.0 / -1.0 / 0.0) in group 0.
    {
        std::vector<uint8_t> page(320, 0);
        page[0] = 127;
        page[64] = uint8_t(0u | (1u << 2) | (3u << 4) | (0u << 6)); // [0, +1, -1, 0]
        auto out = decode_bfp2_control_words(page);
        require((out[0] & 0xffffu) == 0x0000u, "lane 0 decode mismatch");
        require((out[0] >> 16) == 0x3f80u, "lane 1 (+1.0) decode mismatch");
        require((out[1] & 0xffffu) == 0xbf80u, "lane 2 (-1.0) decode mismatch");
        require((out[1] >> 16) == 0x0000u, "lane 3 decode mismatch");
    }
    auto expect_reject = [](const std::vector<uint8_t>& bad, std::string_view needle) {
        bool threw = false;
        try {
            (void)decode_bfp2_control_words(bad);
        } catch (const std::exception& e) {
            threw = true;
            require_str(std::string_view(e.what()).find(needle) != std::string_view::npos,
                        std::string("unexpected decoder error: ") + e.what());
        }
        require(threw, "decoder accepted malformed payload");
    };
    // Invalid code == 2
    {
        std::vector<uint8_t> bad(320, 0);
        bad[0] = 127;
        bad[64] = uint8_t(2u << 2);
        expect_reject(bad, "reserved code 2");
    }
    // Invalid exponent == 255 (even with code == 0)
    {
        std::vector<uint8_t> bad(320, 0);
        bad[5] = 255;
        expect_reject(bad, "non-finite exponent 255");
    }
    // Invalid nonzero code == 1 with exponent == 0 (T024 LOW-1)
    {
        std::vector<uint8_t> bad(320, 0);
        bad[0] = 0;
        bad[64] = 1u;
        expect_reject(bad, "nonzero code with zero exponent");
    }
    // Invalid nonzero code == 3 with exponent == 0
    {
        std::vector<uint8_t> bad(320, 0);
        bad[3] = 0;
        bad[64 + 3 * 4 + 2] = uint8_t(3u << 4);
        expect_reject(bad, "nonzero code with zero exponent");
    }
    // Truncated byte length
    {
        std::vector<uint8_t> bad(319, 0);
        expect_reject(bad, "invalid packed gate byte length");
    }
    std::cout << "self-test-decoder passed (valid + 5 malformed cases)\n";
}

struct MockSessionBackend {
    using Output = int;
    struct Resources {
        bool a = false, b = false, c = false, w = false;
    };

    enum class Fault {
        None,
        OpenFail,
        GridMismatch,
        PartialAllocFail,
        UploadFail,
        EnqueueFail,
        ReadbackFail,
        ReadbackAndDrainAndCloseFail,
        ControlCompareFail,
        CloseReturnsFalse,
    };

    Fault fault = Fault::None;
    bool fail_on_packed = false;
    std::vector<std::string> events;
    bool open = false;
    bool alive_resources = false;

    void open_device() {
        events.push_back("open");
        if (fault == Fault::OpenFail) throw std::runtime_error("mock open failed");
        open = true;
    }
    void verify_live_grid(uint32_t gx, uint32_t gy) {
        events.push_back("grid:" + std::to_string(gx) + "x" + std::to_string(gy));
        if (fault == Fault::GridMismatch) throw std::runtime_error("mock grid mismatch");
    }
    void build_and_allocate(Resources& r, const char* label, bool mixed) {
        events.push_back(std::string("alloc:") + label);
        r.a = true;
        alive_resources = true;
        if (fault == Fault::PartialAllocFail && mixed == fail_on_packed) {
            throw std::runtime_error("mock partial alloc B failed");
        }
        r.b = r.c = r.w = true;
    }
    void upload(Resources&, const char* label, bool mixed) {
        events.push_back(std::string("upload:") + label);
        if (fault == Fault::UploadFail && mixed == fail_on_packed) {
            throw std::runtime_error("mock upload failed");
        }
    }
    void enqueue_workload(Resources&, const char* label, bool mixed) {
        events.push_back(std::string("enqueue:") + label);
        if (fault == Fault::EnqueueFail && mixed == fail_on_packed) {
            throw std::runtime_error("mock enqueue failed");
        }
    }
    int readback(Resources&, const char* label) {
        events.push_back(std::string("readback:") + label);
        if (fault == Fault::ReadbackFail || fault == Fault::ReadbackAndDrainAndCloseFail) {
            throw std::runtime_error("mock readback failed");
        }
        return 1;
    }
    void drain_queue() {
        events.push_back("drain");
        if (fault == Fault::ReadbackAndDrainAndCloseFail) {
            throw std::runtime_error("mock drain failed");
        }
    }
    void release_resources(Resources& r) noexcept {
        events.push_back("release_res");
        r.w = r.c = r.b = r.a = false;
        alive_resources = false;
    }
    int postprocess(int x) { return x; }
    bool evaluate_output(int, const char* label) {
        events.push_back(std::string("eval:") + label);
        if (fault == Fault::ControlCompareFail && std::string_view(label) == "BF16 control") {
            return false;
        }
        return true;
    }
    bool close_device() {
        events.push_back("close");
        require(!alive_resources, "close called while stage resources still alive");
        if (fault == Fault::ReadbackAndDrainAndCloseFail) {
            throw std::runtime_error("mock close threw");
        }
        return fault != Fault::CloseReturnsFalse;
    }
    void release_wrapper() noexcept {
        events.push_back("release_wrapper");
        open = false;
    }
};

void run_lifecycle_self_tests() {
    auto index_of = [](const std::vector<std::string>& ev, const std::string& target) -> size_t {
        auto it = std::find(ev.begin(), ev.end(), target);
        require_str(it != ev.end(), "missing expected lifecycle event: " + target);
        return size_t(it - ev.begin());
    };

    // 1. Normal two-stage pass
    {
        MockSessionBackend m;
        require(run_session_lifecycle(m, 11, 10), "normal lifecycle should return true");
        require(!m.open && !m.alive_resources, "normal lifecycle leaked state");
        require(index_of(m.events, "eval:BF16 control") < index_of(m.events, "alloc:BFP2_B"),
                "control did not precede packed");
        require(index_of(m.events, "close") < index_of(m.events, "release_wrapper"),
                "close must precede wrapper release");
    }
    // 2. Control fails comparison -> packed skipped, clean drain/close/release
    {
        MockSessionBackend m{MockSessionBackend::Fault::ControlCompareFail};
        require(!run_session_lifecycle(m, 11, 10), "control fail should return false");
        require(std::find(m.events.begin(), m.events.end(), "alloc:BFP2_B") == m.events.end(),
                "packed ran despite control failure");
        require(index_of(m.events, "release_res") < index_of(m.events, "close"),
                "stage resources must release before close");
        require(index_of(m.events, "close") < index_of(m.events, "release_wrapper"),
                "close before wrapper release");
    }
    // 3. Open failure -> no close called, original error preserved
    {
        MockSessionBackend m{MockSessionBackend::Fault::OpenFail};
        std::string msg;
        try { (void)run_session_lifecycle(m, 11, 10); } catch (const std::exception& e) { msg = e.what(); }
        require(msg == "mock open failed", "open error not preserved");
        require(std::find(m.events.begin(), m.events.end(), "close") == m.events.end(),
                "close should not run on open failure");
    }
    // 4. Grid mismatch -> close & release run, original error preserved
    {
        MockSessionBackend m{MockSessionBackend::Fault::GridMismatch};
        std::string msg;
        try { (void)run_session_lifecycle(m, 11, 10); } catch (const std::exception& e) { msg = e.what(); }
        require(msg == "mock grid mismatch", "grid error not preserved");
        require(!m.open && index_of(m.events, "close") < index_of(m.events, "release_wrapper"),
                "grid mismatch cleanup wrong");
    }
    // 5. Partial alloc failure -> stage resources released without spurious stage drain, close & release run
    {
        MockSessionBackend m{MockSessionBackend::Fault::PartialAllocFail};
        std::string msg;
        try { (void)run_session_lifecycle(m, 11, 10); } catch (const std::exception& e) { msg = e.what(); }
        require(msg == "mock partial alloc B failed", "partial alloc error not preserved");
        require(!m.alive_resources && !m.open, "partial alloc leaked state");
        require(index_of(m.events, "release_res") < index_of(m.events, "close"),
                "partial alloc did not release before close");
    }
    // 6. Upload / Enqueue / Readback failures -> drain BEFORE release_res BEFORE close BEFORE release_wrapper
    for (auto f : {MockSessionBackend::Fault::UploadFail,
                   MockSessionBackend::Fault::EnqueueFail,
                   MockSessionBackend::Fault::ReadbackFail}) {
        MockSessionBackend m{f};
        std::string msg;
        try { (void)run_session_lifecycle(m, 11, 10); } catch (const std::exception& e) { msg = e.what(); }
        require(!msg.empty(), "fault error lost");
        require(!m.alive_resources && !m.open, "fault leaked state");
        require(index_of(m.events, "drain") < index_of(m.events, "release_res"),
                "must drain BEFORE releasing stage buffers");
        require(index_of(m.events, "release_res") < index_of(m.events, "close"),
                "must release stage buffers BEFORE close");
        require(index_of(m.events, "close") < index_of(m.events, "release_wrapper"),
                "must close BEFORE releasing wrapper");
    }
    // 7. Compound fault: readback fails AND unwind drain fails AND unwind close throws
    //    -> must NOT terminate, must still release resources & wrapper, must preserve ORIGINAL readback error!
    {
        MockSessionBackend m{MockSessionBackend::Fault::ReadbackAndDrainAndCloseFail};
        std::string msg;
        try { (void)run_session_lifecycle(m, 11, 10); } catch (const std::exception& e) { msg = e.what(); }
        require_str(msg == "mock readback failed", "original readback error masked: " + msg);
        require(!m.alive_resources && !m.open, "compound fault leaked state");
        require(index_of(m.events, "drain") < index_of(m.events, "release_res") &&
                    index_of(m.events, "release_res") < index_of(m.events, "close") &&
                    index_of(m.events, "close") < index_of(m.events, "release_wrapper"),
                "compound fault cleanup ordering wrong");
    }
    // 8. Normal close returns false -> wrapper still released, overall result false
    {
        MockSessionBackend m{MockSessionBackend::Fault::CloseReturnsFalse};
        require(!run_session_lifecycle(m, 11, 10), "close=false must fail");
        require(!m.open && index_of(m.events, "close") < index_of(m.events, "release_wrapper"),
                "close=false did not release wrapper");
    }

    std::cout << "self-test-lifecycle passed (10 lifecycle/fault scenarios)\n";
}

[[maybe_unused]] void validate_physical_environment() {
    const char* visible = std::getenv("TT_VISIBLE_DEVICES");
    const char* dram_cores = std::getenv("TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES");
    require(visible != nullptr && std::string_view(visible) == TARGET_BDF &&
                dram_cores != nullptr && std::string_view(dram_cores) == "0" &&
                std::getenv("TT_METAL_SIMULATOR") == nullptr &&
                std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH") == nullptr &&
                std::getenv("TT_METAL_EMULE_MODE") == nullptr,
            "physical runtime requires exact reserved BDF, DRAM programmable cores disabled, and no mock/simulator/emulation backend");
}

}  // namespace

int main(int argc, char** argv) {
    std::cout << std::unitbuf;
    try {
        if (argc == 2 && std::string_view(argv[1]) == "--self-test-decoder") {
            disable_core_dumps();
            run_decoder_self_tests();
            return 0;
        }
        if (argc == 2 && std::string_view(argv[1]) == "--self-test-lifecycle") {
            disable_core_dumps();
            run_lifecycle_self_tests();
            return 0;
        }

        const bool offline = (argc == 7 || argc == 8) && std::string_view(argv[5]) == "--check-descriptor";
        const bool physical = argc == 6 && std::string_view(argv[5]) == "--physical-authorized";
#ifndef T025_ENABLE_PHYSICAL
        if (physical) {
            std::cerr << "physical execution disabled in offline build\n";
            return 2;
        }
#endif
        if (!offline && !physical) {
            std::cerr << "usage: gate_multicore {1|2|4|8|32} fixture-dir /absolute/kernels GRID_XxGRID_Y "
                         "{--check-descriptor saved.yaml [control.bf16] | --physical-authorized}\n"
                         "   or: gate_multicore {--self-test-decoder | --self-test-lifecycle}\n";
            return 2;
        }

        disable_core_dumps();

        const std::string rs = argv[1];
        require(rs == "1" || rs == "2" || rs == "4" || rs == "8" || rs == "32", "unsupported row count");
        const unsigned rows = unsigned(std::stoul(rs));

        const std::filesystem::path dir = argv[2];
        const std::filesystem::path kernels = argv[3];
        require(dir.is_absolute() && kernels.is_absolute(), "fixture and kernel paths must be absolute");
        for (const char* n : {"reader.cpp", "writer.cpp", "compute.cpp"}) {
            require(std::filesystem::is_regular_file(kernels / n), "missing kernel");
        }

        const auto [gx, gy] = parse_grid(argv[4]);
        const auto mapped = map_worker_cores(gx, gy);
        const auto core_set = build_worker_core_set(mapped);

        if (gx == 11 && gy == 10) {
            // Explicitly validate T024/T025 expected 11x10 logical assignment:
            // (0,0)..(10,5) [66 workers] + (0,6)..(5,6) [6 workers], merged into 2 ranges.
            require(mapped.front() == CoreCoord(0, 0) &&
                        mapped[65] == CoreCoord(10, 5) &&
                        mapped[66] == CoreCoord(0, 6) &&
                        mapped.back() == CoreCoord(5, 6) &&
                        core_set.ranges().size() == 2,
                    "11x10 logical core mapping mismatch");
        }

        const auto f = load_fixtures(dir, rows);

        if (offline) {
            if (argc == 8) {
                auto expected_control = bytes_to_u32(read_bytes(argv[7], KT * NT * 2048));
                require(expected_control == f.control, "BF16 control decoder mismatch");
                std::cout << "full BF16 control comparison passed\n";
            }
            std::vector<bfloat16> face(TILE);
            for (unsigned i = 0; i < TILE; ++i) face[i] = std::bit_cast<bfloat16>(uint16_t(i));
            auto row = untilize_nfaces(face, 32, 32);
            require(row.size() == TILE, "bad output untilize size");
            for (unsigned r = 0; r < 32; ++r) {
                for (unsigned c = 0; c < 32; ++c) {
                    const unsigned pos = (2 * (r / 16) + c / 16) * 256 + (r % 16) * 16 + c % 16;
                    require(std::bit_cast<uint16_t>(row[r * 32 + c]) == pos, "bad output untilize order");
                }
            }
            std::vector<bfloat16> zero(32u * 2304u);
            std::vector<float> expected(32u * 2304u, 0.0f);
            require(compare_output(zero, expected, rows, "comparison-zero"), "comparison zero test failed");
            zero[0] = bfloat16(1.0f);
            require(!compare_output(zero, expected, rows, "comparison-fault"), "comparison failed to detect fault");
            zero[0] = std::bit_cast<bfloat16>(uint16_t(0x7f80u));
            require(!compare_output(zero, expected, rows, "comparison-nonfinite"), "comparison missed nonfinite");
            if (rows < 32) {
                zero[0] = bfloat16(0.0f);
                zero[rows * 2304] = bfloat16(1.0f);
                require(!compare_output(zero, expected, rows, "comparison-padding-fault"),
                        "comparison missed padding fault");
            }
            auto d = umd::ClusterDescriptor::create_from_yaml(argv[6]);
            const auto id = validate_target(*d);
            std::cout << "offline fixtures/face/untilize/comparison/grid/descriptor passed"
                      << " rows=" << rows << " grid=" << gx << "x" << gy
                      << " ranges=" << core_set.ranges().size() << " logical=" << id << '\n';
            return 0;
        }

#ifdef T025_ENABLE_PHYSICAL
        validate_physical_environment();
        std::cout << "begin physical discovery (TT_VISIBLE_DEVICES=" << TARGET_BDF << ")\n";
        require(GetNumAvailableDevices() == 1 && GetNumPCIeDevices() == 1,
                "expected one available device and one PCIe device");
        const auto descriptor_path = SerializeClusterDescriptor();
        const auto d = umd::ClusterDescriptor::create_from_yaml(descriptor_path);
        const auto id = validate_target(*d);
        std::cout << "descriptor=" << descriptor_path << " logical=" << id << " BDF=" << TARGET_BDF << '\n';

        MetalSessionBackend session{id, &f, rows, kernels.string(), nullptr};
        const bool ok = run_session_lifecycle(session, gx, gy);
        return ok ? 0 : 1;
#else
        return 2;
#endif
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
