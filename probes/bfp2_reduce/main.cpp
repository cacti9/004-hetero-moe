// SPDX-License-Identifier: Apache-2.0
// One-tile mixed-format probe. Kernel sources adapted from TT Metal single-core matmul example.
#include <tt-metalium/workload/legacy/host_api.hpp>
#include <tt-metalium/execution/distributed.hpp>
#include <tt-metalium/discovery/cluster.hpp>
#include <tt-umd/cluster_descriptor.hpp>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <cstdlib>
#include <filesystem>
#include <string_view>
#include <tt-metalium/mesh/legacy/device.hpp>
#include <tt-metalium/workload/legacy/tensor_accessor_args.hpp>
#include <tt-metalium/data_formats/bfloat16.hpp>
#include <tt-metalium/data_formats/tilize_utils.hpp>
#include <cmath>
#include <bit>
#include <limits>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <string>
using namespace tt;
using namespace tt::tt_metal;

static std::vector<uint8_t> read_file(const char* path, size_t size) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f || f.tellg() != static_cast<std::streamoff>(size)) throw std::runtime_error(std::string("wrong size or cannot open: ") + path);
    f.seekg(0); std::vector<uint8_t> v(size); f.read(reinterpret_cast<char*>(v.data()), size);
    if (!f) throw std::runtime_error("short read"); return v;
}
static std::vector<uint32_t> words(const std::vector<uint8_t>& v) {
    std::vector<uint32_t> w(v.size()/4);
    for (size_t i=0;i<w.size();++i) for (int j=0;j<4;++j) w[i] |= uint32_t(v[4*i+j]) << (8*j);
    return w;
}
static std::vector<uint32_t> pack_bf(const std::vector<bfloat16>& v) {
    std::vector<uint32_t> w(v.size()/2);
    for (size_t i=0;i<w.size();++i) w[i] = uint32_t(std::bit_cast<uint16_t>(v[2*i])) | (uint32_t(std::bit_cast<uint16_t>(v[2*i+1])) << 16);
    return w;
}
static constexpr std::string_view target_bdf = "0000:19:00.0";

static void disable_core_dumps() {
    rlimit limit{0, 0};
    if (setrlimit(RLIMIT_CORE, &limit) || prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) ||
        getrlimit(RLIMIT_CORE, &limit) || limit.rlim_cur != 0 || limit.rlim_max != 0 ||
        prctl(PR_GET_DUMPABLE, 0L, 0L, 0L, 0L) != 0) {
        throw std::runtime_error("could not verify core dump suppression");
    }
    std::cout << "RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0\n";
}

static ChipId validate_target(const umd::ClusterDescriptor& desc) {
    const auto& bdfs = desc.get_chip_pci_bdfs();
    const auto& mmio = desc.get_chips_with_mmio();
    if (desc.get_arch() != tt::ARCH::BLACKHOLE || desc.get_number_of_chips() != 1 ||
        bdfs.size() != 1 || mmio.size() != 1 || bdfs.begin()->second != target_bdf ||
        !mmio.contains(bdfs.begin()->first)) {
        throw std::runtime_error("descriptor does not contain exactly the reserved Blackhole PCI BDF");
    }
    return bdfs.begin()->first;
}

static std::vector<bfloat16> run(const std::shared_ptr<distributed::MeshDevice>& dev, const std::vector<uint32_t>& a, const std::vector<uint32_t>& b, bool mixed, uint32_t kt, const std::string& kernels) {
    auto& cq=dev->mesh_command_queue(); distributed::MeshWorkload workload;
    auto range=distributed::MeshCoordinateRange(dev->shape()); Program p=CreateProgram(*dev); CoreCoord core({0,0});
    auto alloc=[&](uint32_t size, uint32_t page) { return distributed::MeshBuffer::create(distributed::ReplicatedBufferConfig{.size=size}, distributed::DeviceLocalBufferConfig{.page_size=page,.buffer_type=BufferType::DRAM}, dev.get()); };
    auto A=alloc(kt*2048,2048), B=alloc(kt*(mixed ? 320 : 2048),mixed ? 320 : 2048), C=alloc(2048,2048);
    auto cb=[&](uint32_t id, uint32_t size, DataFormat format) { CreateCircularBuffer(p, core, CircularBufferConfig(size, {{id,format}}).set_page_size(id,size)); };
    cb(CBIndex::c_0,2048,DataFormat::Float16_b); cb(CBIndex::c_1,mixed ? 320 : 2048,mixed ? DataFormat::Bfp2_b : DataFormat::Float16_b); cb(CBIndex::c_16,2048,DataFormat::Float16_b);
    std::vector<uint32_t> rargs; TensorAccessorArgs(*A).append_to(rargs); TensorAccessorArgs(*B).append_to(rargs);
    auto r=CreateKernel(p,kernels+"/reader.cpp",core,DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=rargs});
    std::vector<uint32_t> wargs; TensorAccessorArgs(*C).append_to(wargs);
    auto w=CreateKernel(p,kernels+"/writer.cpp",core,DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wargs});
    CreateKernel(p,kernels+"/compute.cpp",core,ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.compile_args={1,kt,1}});
    if (A->address()>UINT32_MAX || B->address()>UINT32_MAX || C->address()>UINT32_MAX) throw std::runtime_error("DRAM address exceeds kernel argument width");
    SetRuntimeArgs(p,r,core,{uint32_t(A->address()),uint32_t(B->address()),1,kt,1}); SetRuntimeArgs(p,w,core,{uint32_t(C->address()),1,1,1});
    distributed::EnqueueWriteMeshBuffer(cq,A,a,true); distributed::EnqueueWriteMeshBuffer(cq,B,b,true);
    workload.add_program(range,std::move(p));
    std::cout << "enqueue workload (includes kernel JIT on cache miss)\n";
    distributed::EnqueueMeshWorkload(cq,workload,false);
    std::cout << "workload enqueue returned; reading output\n";
    std::vector<uint32_t> out(512); distributed::EnqueueReadMeshBuffer(cq,out,C,true);
    distributed::Finish(cq);
    std::vector<bfloat16> tile(1024); for (size_t i=0;i<1024;++i) tile[i]=std::bit_cast<bfloat16>(uint16_t(out[i/2] >> (16*(i%2))));
    return untilize_nfaces(tile,32,32);
}
int main(int argc,char** argv) {
    const bool offline = argc == 9 && std::string_view(argv[7]) == "--check-descriptor";
    if (argc!=7 && !offline) {
        std::cerr << "usage: probe Kt activation.bf16 weights.bfp2 control.bf16 expected.bf16 /absolute/kernels [--check-descriptor saved.yaml]\n";
        return 2;
    }
    std::cout << std::unitbuf;
    try {
        disable_core_dumps();
        const std::string_view ktarg(argv[1]);
        if (ktarg != "1" && ktarg != "2") throw std::runtime_error("Kt must be 1 or 2");
        const uint32_t kt = ktarg == "1" ? 1 : 2;
        const std::filesystem::path kernels(argv[6]);
        if (!kernels.is_absolute()) throw std::runtime_error("kernel directory must be absolute");
        for (const char* filename : {"reader.cpp", "writer.cpp", "compute.cpp"}) {
            if (!std::filesystem::is_regular_file(kernels / filename)) throw std::runtime_error(std::string("missing kernel: ") + filename);
        }
        auto packed=read_file(argv[3],kt*320), raw=read_file(argv[5],2048);
        auto av=read_file(argv[2],kt*2048), bv=read_file(argv[4],kt*2048);
        auto unpack_bf=[](const std::vector<uint8_t>& bytes) {
            std::vector<bfloat16> v(bytes.size()/2);
            for(size_t i=0;i<v.size();++i) { v[i]=std::bit_cast<bfloat16>(uint16_t(uint16_t(bytes[2*i]) | (uint16_t(bytes[2*i+1])<<8))); if (!std::isfinite(float(v[i]))) throw std::runtime_error("BF16 input must be finite"); }
            return v;
        };
        auto expected=unpack_bf(raw), ar=unpack_bf(av), br=unpack_bf(bv);
        std::vector<bfloat16> at, bt;
        for (uint32_t t=0;t<kt;++t) {
            std::vector<bfloat16> aa(ar.begin()+t*1024,ar.begin()+(t+1)*1024), bb(br.begin()+t*1024,br.begin()+(t+1)*1024);
            auto ta=tilize_nfaces(aa,32,32), tb=tilize_nfaces(bb,32,32);
            at.insert(at.end(),ta.begin(),ta.end()); bt.insert(bt.end(),tb.begin(),tb.end());
        }
        auto a=pack_bf(at), control=pack_bf(bt), mixed_weights=words(packed);
        if (offline) {
            const auto desc = umd::ClusterDescriptor::create_from_yaml(argv[8]);
            const auto id = validate_target(*desc);
            std::cout << "offline fixture/kernel-path/descriptor checks passed: Kt=" << kt << " logical=" << id << " BDF=" << target_bdf << '\n';
            return 0;
        }
        const char* visible = std::getenv("TT_VISIBLE_DEVICES");
        if (!visible || visible != target_bdf || std::getenv("TT_METAL_SIMULATOR") ||
            std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH") || std::getenv("TT_METAL_EMULE_MODE")) {
            throw std::runtime_error("requires the exact reserved PCI BDF visibility mask and a physical runtime");
        }
        std::cout << "begin physical discovery (TT_VISIBLE_DEVICES=" << visible << ")\n";
        if (GetNumAvailableDevices() != 1 || GetNumPCIeDevices() != 1) {
            throw std::runtime_error("expected one available device and one PCIe device");
        }
        const auto descriptor_path = SerializeClusterDescriptor();
        const auto desc = umd::ClusterDescriptor::create_from_yaml(descriptor_path);
        const auto id = validate_target(*desc);
        std::cout << "descriptor=" << descriptor_path << " logical=" << id << " BDF=" << target_bdf << '\n';
        auto dev=distributed::MeshDevice::create_unit_mesh(id);
        std::cout << "unit mesh open returned\n";
        bool pass=true;
        for(bool mixed : {false,true}) {
            const char* label = mixed ? "BFP2_B" : "BF16 control";
            std::cout << "begin " << label << '\n';
            auto actual=run(dev,a,mixed ? mixed_weights : control,mixed,kt,kernels.string());
            size_t mismatches=0; float max_abs=0;
            for(size_t i=0;i<1024;++i) { float x=float(actual[i]), y=float(expected[i]); if (!std::isfinite(x) || x!=y) { if (mismatches<8) std::cerr << (mixed?"mixed":"control") << " [" << i/32 << "," << i%32 << "] expected=" << y << " actual=" << x << '\n'; ++mismatches; } if (std::isfinite(x)) max_abs=std::max(max_abs,std::abs(x-y)); }
            std::cout << label << " mismatches=" << mismatches << " max_abs=" << max_abs << '\n';
            if (mismatches != 0) {
                pass=false;
                if (!mixed) std::cout << "BF16 control failed; skipping BFP2_B\n";
                break;
            }
        }
        distributed::Finish(dev->mesh_command_queue());
        std::cout << "queues drained; closing mesh\n";
        const bool closed = dev->close();
        std::cout << "explicit mesh close returned " << closed << '\n';
        dev.reset();
        std::cout << "mesh wrapper released; awaiting process exit\n";
        return (pass && closed)?0:1;
    } catch(const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
