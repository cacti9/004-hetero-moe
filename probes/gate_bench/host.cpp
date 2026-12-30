// Separate benchmark; reuse the frozen T025 implementation without modifying it.
#define main t025_original_main
#include "../gate_multicore/metal_host_t025.cpp"
#undef main
#include <chrono>
#include <algorithm>

using Clock = std::chrono::steady_clock;
static double percentile(std::vector<double> x, double p) {
    require(!x.empty(), "empty samples");
    std::sort(x.begin(), x.end());
    // Nearest rank, one-based, no interpolation.
    return x.at(static_cast<size_t>(std::ceil(p * x.size())) - 1);
}
static unsigned count_arg(const char* s, unsigned max) {
    std::string v(s);
    require(!v.empty() && v.find_first_not_of("0123456789") == std::string::npos, "invalid count");
    unsigned long n = std::stoul(v);
    require(n > 0 && n <= max, "count out of range");
    return static_cast<unsigned>(n);
}
#ifdef T025_ENABLE_PHYSICAL
static bool bench_stage(MetalSessionBackend& b, const char* label, bool mixed, unsigned warmups, unsigned samples) {
    MetalSessionBackend::Resources r;
    struct Release { MetalSessionBackend& b; MetalSessionBackend::Resources& r; ~Release() { b.release_resources(r); } } release{b,r};
    StageDrainGuard guard(label, [&] { b.drain_queue(); });
    b.build_and_allocate(r, label, mixed);
    guard.mark_queue_dirty();
    auto u0 = Clock::now(); b.upload(r, label, mixed); b.drain_queue(); auto u1 = Clock::now();
    auto dispatch = [&] {
        auto a = Clock::now(); b.enqueue_workload(r, label, mixed); b.drain_queue(); auto z = Clock::now();
        return std::chrono::duration<double, std::micro>(z-a).count();
    };
    const double cold = dispatch(); // includes JIT on cache miss, not assumed cold on cache hit
    for (unsigned i=0; i<warmups; ++i) (void)dispatch();
    auto read_and_check = [&](const char* phase) {
        auto a=Clock::now(); auto raw=b.readback(r,label); b.drain_queue(); auto z=Clock::now();
        std::cout << label << ' ' << phase << " readback_us=" << std::chrono::duration<double,std::micro>(z-a).count() << '\n';
        return b.evaluate_output(b.postprocess(raw), phase);
    };
    if (!read_and_check("pre")) return false;
    std::vector<double> values; values.reserve(samples);
    for (unsigned i=0; i<samples; ++i) values.push_back(dispatch());
    if (!read_and_check("post")) return false;
    guard.mark_drained();
    std::cout << label << " upload_us=" << std::chrono::duration<double,std::micro>(u1-u0).count()
              << " first_dispatch_us=" << cold << " (may include JIT) warmups=" << warmups << " samples=" << samples
              << " dispatch_finish_us p50=" << percentile(values,.50) << " p95=" << percentile(values,.95)
              << " p99=" << percentile(values,.99) << '\n';
    return true;
}
#endif
int main(int argc, char** argv) {
    try {
        if (argc > 1 && std::string_view(argv[1]) == "--t025-offline") {
            // Expose only the original offline validation path, never its physical path.
            require((argc == 8 || argc == 9) && std::string_view(argv[6]) == "--check-descriptor", "offline validation arguments required");
            return t025_original_main(argc-1, argv+1);
        }
        if (argc==2 && std::string_view(argv[1])=="--self-test-stats") {
            std::vector<double> v; for(int i=100;i>=1;--i) v.push_back(i);
            require(percentile(v,.50)==50 && percentile(v,.95)==95 && percentile(v,.99)==99, "percentile test failed");
            require(percentile({7},.99)==7 && percentile({4,1,3,2},.95)==4, "small sample test failed");
            bool rejected=false; try { (void)percentile({},.5); } catch (...) { rejected=true; }
            require(rejected, "empty sample accepted");
            std::cout << "stats self-test passed\n"; return 0;
        }
        if (argc!=8 || std::string_view(argv[7])!="--physical-authorized") {
            std::cerr << "usage: host ROWS /absolute/fixture /absolute/kernels GRID WARMUPS SAMPLES --physical-authorized\n"; return 2;
        }
#ifndef T025_ENABLE_PHYSICAL
        std::cerr << "physical execution disabled in offline build\n"; return 2;
#else
        disable_core_dumps();
        std::string rs=argv[1]; require(rs=="1"||rs=="2"||rs=="4"||rs=="8"||rs=="32", "unsupported rows");
        unsigned rows=std::stoul(rs), warmups=count_arg(argv[5],10000), samples=count_arg(argv[6],100000);
        std::filesystem::path dir=argv[2], kernels=argv[3];
        require(dir.is_absolute() && kernels.is_absolute(), "paths must be absolute");
        for (const char* n : {"reader.cpp","writer.cpp","compute.cpp"}) require(std::filesystem::is_regular_file(kernels/n),"missing kernel");
        auto [gx,gy]=parse_grid(argv[4]); (void)build_worker_core_set(map_worker_cores(gx,gy));
        auto f=load_fixtures(dir,rows);
        validate_physical_environment();
        require(GetNumAvailableDevices()==1 && GetNumPCIeDevices()==1,"expected one available PCIe device");
        auto d=umd::ClusterDescriptor::create_from_yaml(SerializeClusterDescriptor());
        auto id=validate_target(*d);
        MetalSessionBackend b{id,&f,rows,kernels.string(),nullptr};
        b.open_device();
        bool pass=false;
        try {
            b.verify_live_grid(gx,gy);
            pass=bench_stage(b,"BF16 control",false,warmups,samples);
            if (pass) pass=bench_stage(b,"BFP2_B",true,warmups,samples);
            b.drain_queue();
        } catch (...) {
            try { b.drain_queue(); } catch (...) {}
            try { (void)b.close_device(); } catch (...) {}
            b.release_wrapper(); throw;
        }
        bool closed=b.close_device(); b.release_wrapper(); return pass && closed ? 0 : 1;
#endif
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
