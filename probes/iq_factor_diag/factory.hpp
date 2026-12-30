#pragma once
#include <tt-metalium/data_formats/tile.hpp>
#include <tt-metalium/execution/distributed.hpp>
#include <tt-metalium/mesh/legacy/device.hpp>
#include <tt-metalium/workload/legacy/host_api.hpp>
#include <tt-metalium/workload/legacy/tensor_accessor_args.hpp>
#include <tt-metalium/workload/legacy/circular_buffer_constants.h>

namespace diag {
namespace distributed=tt::tt_metal::distributed;
using Buffer=std::shared_ptr<distributed::MeshBuffer>;
struct Work {
    Buffer x,v,side,trace,y;
    std::unique_ptr<distributed::MeshWorkload> launch;
};
inline Work build(distributed::MeshDevice& dev,const std::string& kernels,unsigned rows) {
    using namespace tt;
    using namespace tt::tt_metal;
    if(dev.shape().mesh_size()!=1 || (rows!=1 && rows!=8)) throw std::runtime_error("one device, M1/M8 only");
    auto alloc=[&](uint32_t count,uint32_t page) {
        return distributed::MeshBuffer::create(distributed::ReplicatedBufferConfig{.size=count*page},
            distributed::DeviceLocalBufferConfig{.page_size=page,.buffer_type=BufferType::DRAM},&dev);
    };
    auto addr=[](const Buffer& b) {
        if(!b || b->address()>UINT32_MAX || b->address()%64) throw std::runtime_error("bad DRAM address");
        return uint32_t(b->address());
    };
    Work w{alloc(16,512),alloc(16,320),alloc(2,4096),alloc(4,1024),alloc(1,512)};
    const CoreCoord core{0,0};
    auto p=CreateProgram(dev);
    auto cb=[&](uint8_t id,unsigned page,unsigned height,unsigned depth,DataFormat fmt) {
        CircularBufferConfig cfg(page*depth,{{id,fmt}});
        cfg.set_page_size(id,page).set_tile_dims(id,tt::tt_metal::Tile({height,32}));
        if(cfg.page_sizes()[id]!=page || cfg.total_size()!=depth*page) throw std::runtime_error("CB size");
        CreateCircularBuffer(p,core,cfg);
    };
    cb(0,512,8,8,DataFormat::Float16_b);
    cb(1,320,32,8,DataFormat::Bfp2_b);
    cb(2,4096,32,1,DataFormat::Float32);
    cb(17,1024,8,4,DataFormat::Float32);
    cb(16,512,8,1,DataFormat::Float16_b);
    std::vector<uint32_t> ra,wa;
    for(const auto& b:{w.x,w.v,w.side}) TensorAccessorArgs(*b).append_to(ra);
    for(const auto& b:{w.trace,w.y}) TensorAccessorArgs(*b).append_to(wa);
    if(ra!=std::vector<uint32_t>{2,512,2,320,2,4096} || wa!=std::vector<uint32_t>{2,1024,2,512})
        throw std::runtime_error("tensor accessor descriptor differs from offline model");
    auto reader=CreateKernel(p,kernels+"/reader.cpp",core,
        DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
    auto writer=CreateKernel(p,kernels+"/writer.cpp",core,
        DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
    std::vector<UnpackToDestMode> modes(NUM_CIRCULAR_BUFFERS,UnpackToDestMode::Default);
    modes[2]=UnpackToDestMode::UnpackToDestFp32;
    CreateKernel(p,kernels+"/compute.cpp",core, ComputeConfig{.math_fidelity=MathFidelity::HiFi4,
        .fp32_dest_acc_en=true,.dst_full_sync_en=false,.unpack_to_dest_mode=modes,.compile_args={16,rows}});
    SetRuntimeArgs(p,reader,core,{addr(w.x),addr(w.v),addr(w.side)});
    SetRuntimeArgs(p,writer,core,{addr(w.trace),addr(w.y)});
    w.launch=std::make_unique<distributed::MeshWorkload>();
    w.launch->add_program(distributed::MeshCoordinateRange(dev.shape()),std::move(p));
    return w;
}
}
