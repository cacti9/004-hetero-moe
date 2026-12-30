// Link check only. No discovery, enqueue, readback or device entry point.
#include "../expert_bfp8/common.hpp"
#include "kernels/jobs.hpp"
#include <tt-metalium/data_formats/tile.hpp>

namespace down_reuse {
using namespace full_expert;
using Stages = std::vector<std::unique_ptr<d::MeshWorkload>>;
struct Pair {
    full_expert::Buffer hidden, down, out;
    Stages waves, reuse;
};

Pair build(d::MeshDevice& dev, const std::string& kernels) {
    Pair pair{alloc(dev,72*512,512), alloc(dev,72*160*1088,1088), alloc(dev,160*512,512)};
    const auto a = address(pair.hidden), b = address(pair.down), y = address(pair.out);
    std::vector<uint32_t> ra, wa;
    TensorAccessorArgs(*pair.hidden).append_to(ra);
    TensorAccessorArgs(*pair.down).append_to(ra);
    TensorAccessorArgs(*pair.out).append_to(wa);
    require(ra==std::vector<uint32_t>{2,512,2,1088} && wa==std::vector<uint32_t>{2,512},"unexpected accessor");
    auto stage = [&](bool reuse, unsigned wave) {
        const unsigned count = wave ? nt-workers : workers;
        validate_projection(kt,nt,wave*workers,count);
        const auto cv = cores(count);
        const auto all = core_set(cv);
        auto p = CreateProgram(dev);
        auto cb = [&](uint8_t id,unsigned page,unsigned height,unsigned depth,DataFormat fmt) {
            CircularBufferConfig cfg(page*depth,{{id,fmt}});
            cfg.set_page_size(id,page).set_tile_dims(id,tt::tt_metal::Tile({height,32}));
            require(cfg.page_sizes()[id]==page && cfg.total_size()==depth*page,"wrong M8 CB geometry");
            CreateCircularBuffer(p,all,cfg);
        };
        cb(CBIndex::c_0,512,8,8,DataFormat::Float16_b);
        cb(CBIndex::c_1,1088,32,8,DataFormat::Bfp8_b);
        cb(CBIndex::c_16,512,8,1,DataFormat::Float16_b);
        auto r = CreateKernel(p,kernels+"/reader.cpp",all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
        auto w = CreateKernel(p,kernels+"/writer.cpp",all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
        auto c = CreateKernel(p,kernels+"/compute.cpp",all,
            ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true,.dst_full_sync_en=false});
        for (unsigned i=0; i<count; ++i) {
            const auto j = plan(reuse,wave,i);
            require(j.count && j.count<=2 && j.page(j.count-1)<nt,"invalid job range");
            SetRuntimeArgs(p,r,cv[i],{a,b,j.first,j.count});
            SetRuntimeArgs(p,c,cv[i],{j.count});
            SetRuntimeArgs(p,w,cv[i],{y,j.first,j.count});
        }
        auto workload = std::make_unique<d::MeshWorkload>();
        workload->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p));
        (reuse ? pair.reuse : pair.waves).push_back(std::move(workload));
    };
    stage(false,0); stage(false,1); stage(true,0);
    return pair;
}
} // namespace down_reuse
