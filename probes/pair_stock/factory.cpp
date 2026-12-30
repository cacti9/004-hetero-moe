// Link-only library: no entry point, device opener, queue calls or launch permission.
#include "pair.hpp"
#include "../expert_host/factory.hpp"
#include "../expert_bfp8/factory.hpp"
#include <set>

namespace full_expert {
struct Matched {
    stock::Weights payload;
    std::array<Work,2> serial,paired;
    std::vector<std::unique_ptr<d::MeshWorkload>> waves;
};
struct Binding { Buffer a,b,c; };
static Binding bind_owner(const Work& w,stock::Stage s){
    switch(s){
        case stock::G:return {w.x,w.g,w.gate_out};
        case stock::U:return {w.x,w.u,w.up_out};
        case stock::A:return {w.gate_out,w.up_out,w.hidden};
        case stock::Y:return {w.hidden,w.down,w.out};
    }
    throw std::runtime_error("bad owner");
}
static auto access(const Binding& job){
    std::vector<uint32_t> in,out;
    TensorAccessorArgs(*job.a).append_to(in); TensorAccessorArgs(*job.b).append_to(in);
    TensorAccessorArgs(*job.c).append_to(out);
    return std::pair{in,out};
}
// Caller would own the approved mesh and must retain all buffers through completion.
Matched build_matched(d::MeshDevice& dev,const std::string& kernels,const std::string& frozen){
    auto grid=dev.compute_with_storage_grid_size();
    require(dev.num_devices()==1&&grid.x==11&&grid.y==10,"single 11x10 only");
    auto schedule=stock::plan(true); stock::check(schedule,true);
    Matched m{stock::synthetic()};
    auto x=alloc(dev,160*512,512);
    std::set<uint32_t> bases{address(x)};
    for(unsigned e:{0,1}){
        auto weight=[&]{return alloc(dev,11520*1088,1088);};
        auto aux=[&]{return alloc(dev,72*512,512);};
        Work& w=m.paired[e];
        w=Work{x,weight(),weight(),weight(),aux(),aux(),aux(),alloc(dev,160*512,512)};
        auto& v=m.serial[e]; v=build_small(dev,w,kernels,frozen);
        require(v.stages.size()==5&&v.x!=w.x,"invalid control");
        for(auto& b:{w.g,w.u,w.down,w.gate_out,w.up_out,w.hidden,w.out,
                     v.x,v.gate_out,v.up_out,v.hidden,v.out})
            require(bases.insert(address(b)).second,"duplicate DRAM base");
    }
    for(auto& wave:schedule){
        auto first=wave.front(); auto depth=stock::kt(first.s);
        bool act=depth==0;
        auto cv=cores(wave.size()); auto all=core_set(cv); auto p=CreateProgram(dev);
        if(act){
            for(auto id:{CBIndex::c_0,CBIndex::c_1,CBIndex::c_16})add_cb(p,all,id,2048,DataFormat::Float16_b);
        }else{
            auto cb=[&](uint8_t id,unsigned page,unsigned h,unsigned pages,DataFormat fmt){
                CircularBufferConfig cfg(page*pages,{{id,fmt}});
                cfg.set_page_size(id,page).set_tile_dims(id,tt::tt_metal::Tile({h,32}));
                require(cfg.page_sizes()[id]==page&&cfg.total_size()==page*pages,"CB mismatch");
                CreateCircularBuffer(p,all,cfg);
            };
            cb(CBIndex::c_0,512,8,8,DataFormat::Float16_b);
            cb(CBIndex::c_1,1088,32,8,DataFormat::Bfp8_b);
            cb(CBIndex::c_16,512,8,1,DataFormat::Float16_b);
        }
        auto layout=access(bind_owner(m.paired[first.e],first.s));
        auto [ra,wa]=layout; std::vector<uint32_t> ca;
        if(!act){ra.push_back(2);ca={depth,2};}
        auto reader=CreateKernel(p,kernels+(act?"/bridge_reader.cpp":"/reader_g8d8.cpp"),all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
        auto writer=CreateKernel(p,kernels+(act?"/bridge_writer.cpp":"/writer8.cpp"),all,
            DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
        CreateKernel(p,act?frozen+"/activation_compute.cpp":kernels+"/compute_g8d8.cpp",all,
            ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true,.compile_args=ca});
        for(unsigned i=0;i<wave.size();++i){
            auto [e,s,n]=wave[i]; auto b=bind_owner(m.paired[e],s);
            require(access(b)==layout,"different accessor in wave");
            auto args=reader_args(address(b.a),address(b.b),n,depth,stock::nt(s));
            if(act) args.resize(3);
            SetRuntimeArgs(p,reader,cv[i],args);
            SetRuntimeArgs(p,writer,cv[i],{address(b.c),n});
        }
        auto workload=std::make_unique<d::MeshWorkload>();
        workload->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p));
        m.waves.push_back(std::move(workload));
    }
    return m;
}
}
