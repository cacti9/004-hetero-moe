#pragma once
#include <tt-metalium/data_formats/tile.hpp>
#include "kernels/protocol.hpp"
namespace full_expert {
inline Work build_pair(d::MeshDevice& dev,const std::string& kernels) {
    constexpr unsigned kt=160,nt=72;
    Work w{alloc(dev,kt*512,512),alloc(dev,kt*nt*576,576),alloc(dev,nt*512,512)};
    validate_projection(kt,nt,0,nt);
    auto& a=w.x; auto& b=w.b; auto& c=w.out;
    for(unsigned transpose:{0u,1u}) {
        auto cv=cores(nt); auto all=core_set(cv); auto p=CreateProgram(dev);
        auto cb = [&](uint8_t id,unsigned page,unsigned height,unsigned depth,DataFormat fmt) {
            CircularBufferConfig cfg(page*depth,{{id,fmt}});
            cfg.set_page_size(id,page).set_tile_dims(id,tt::tt_metal::Tile({height,32}));
            require(cfg.page_sizes()[id]==page && cfg.total_size()==depth*page,"wrong M8 CB geometry");
            CreateCircularBuffer(p,all,cfg);
        };
        cb(CBIndex::c_0,512,8,8,DataFormat::Float16_b);
        constexpr auto fmt=expert::bits==4?DataFormat::Bfp4_b:DataFormat::Bfp8_b;
        constexpr auto page=gate_overlap::b_page<expert::bits>;
        static_assert(page==expert::bfp_page && tt::tile_size(fmt)==page);
        static_assert(unsigned(fmt)==(expert::bits==4?7:6));
        static_assert(gate_overlap::depth<2> ==8 && gate_overlap::group<2> ==8);
        require(b->page_size()==page && b->size()==kt*nt*page,"bad projection B buffer");
        cb(CBIndex::c_1,page,32,8,fmt);
        cb(CBIndex::c_16,512,8,1,DataFormat::Float16_b);
        std::vector<uint32_t> ra,wa,ca;
        TensorAccessorArgs(*a).append_to(ra); TensorAccessorArgs(*b).append_to(ra);
        TensorAccessorArgs(*c).append_to(wa);
        ra.push_back(2); ra.push_back(expert::bits); ca={kt,2,transpose};
        auto reader=CreateKernel(p,kernels+"/reader_g8d8.cpp",all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
        auto writer=CreateKernel(p,kernels+"/writer8.cpp",all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
        CreateKernel(p,kernels+"/compute_g8d8.cpp",all,
            ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true,.compile_args=ca});
        for(unsigned i=0;i<nt;++i) {
            auto args=reader_args(address(a),address(b),i,kt,nt);
            SetRuntimeArgs(p,reader,cv[i],args);
            SetRuntimeArgs(p,writer,cv[i],{address(c),i});
        }
        auto workload=std::make_unique<d::MeshWorkload>();
        workload->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p));
        w.stages.push_back(std::move(workload));
    }
    return w;
}
}
