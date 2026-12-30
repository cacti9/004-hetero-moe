#pragma once
#include <tt-metalium/data_formats/tile.hpp>
#include "kernels/protocol.hpp"
namespace full_expert {
inline Work build_small(d::MeshDevice& dev,const Work& control,const std::string& kernels,const std::string& frozen) {
    Work w{alloc(dev,160*512,512),control.g,control.u,control.down,
           alloc(dev,72*512,512),alloc(dev,72*512,512),alloc(dev,72*512,512),alloc(dev,160*512,512)};
    auto stage = [&](Buffer a, Buffer b, Buffer c, unsigned kt, unsigned nt, unsigned base, unsigned count) {
        const bool act = kt==0;
        if (!act) validate_projection(kt,nt,base,count);
        auto cv=cores(count); auto all=core_set(cv); auto p=CreateProgram(dev);
        if (act) {
            for (auto id : {CBIndex::c_0,CBIndex::c_1,CBIndex::c_16}) add_cb(p,all,id,2048,DataFormat::Float16_b);
        } else {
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
        }
        std::vector<uint32_t> ra,wa,ca;
        TensorAccessorArgs(*a).append_to(ra); TensorAccessorArgs(*b).append_to(ra);
        TensorAccessorArgs(*c).append_to(wa);
        if (!act) { ra.push_back(2); ra.push_back(expert::bits); ca={kt,2}; }
        auto reader=CreateKernel(p,kernels+(act?"/bridge_reader.cpp":"/reader_g8d8.cpp"),all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
        auto writer=CreateKernel(p,kernels+(act?"/bridge_writer.cpp":"/writer8.cpp"),all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
        CreateKernel(p,act?frozen+"/activation_compute.cpp":kernels+"/compute_g8d8.cpp",all,
            ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true,.compile_args=ca});
        for(unsigned i=0;i<count;++i) {
            auto args=reader_args(address(a),address(b),base+i,kt,nt);
            if(act) args.resize(3);
            SetRuntimeArgs(p,reader,cv[i],args);
            SetRuntimeArgs(p,writer,cv[i],{address(c),base+i});
        }
        auto workload=std::make_unique<d::MeshWorkload>();
        workload->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p));
        w.stages.push_back(std::move(workload));
    };
    stage(w.x,w.g,w.gate_out,160,72,0,72);
    stage(w.x,w.u,w.up_out,160,72,0,72);
    stage(w.gate_out,w.up_out,w.hidden,0,72,0,72);
    stage(w.hidden,w.down,w.out,72,160,0,110);
    stage(w.hidden,w.down,w.out,72,160,110,50);
    return w;
}
}
