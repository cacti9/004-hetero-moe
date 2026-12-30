// Experimental full expert program factory. Offline executable never opens a device.
// Caller-supplied input must already be tiled into Metalium BF16 face order.
#include <tt-metalium/workload/legacy/host_api.hpp>
#include <tt-metalium/execution/distributed.hpp>
#include <tt-metalium/mesh/legacy/device.hpp>
#include <tt-metalium/workload/legacy/tensor_accessor_args.hpp>
#include <tt_stl/span.hpp>
#include <cstdint>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
using namespace tt;
using namespace tt::tt_metal;
namespace d=tt::tt_metal::distributed;
namespace full_expert {
using Buffer=std::shared_ptr<d::MeshBuffer>;
struct Inputs { std::vector<uint32_t> x, gate, up, down; };
struct Work {
 Buffer x,g,u,down,gate_out,up_out,hidden,out;
 std::vector<std::unique_ptr<d::MeshWorkload>> stages;
};
static void require(bool b,const char* s) { if(!b) throw std::runtime_error(s); }
static std::vector<CoreCoord> cores(unsigned count) {
 require(count>0 && count<=110,"invalid core count"); std::vector<CoreCoord> v;
 for(unsigned i=0;i<count;++i) v.emplace_back(i%11,i/11);
 return v;
}
static CoreRangeSet core_set(const std::vector<CoreCoord>& v) {return CoreRangeSet(ttsl::Span<const CoreCoord>(v.data(),v.size()));}
static Buffer alloc(d::MeshDevice& dev,uint32_t size,uint32_t page) {
 return d::MeshBuffer::create(d::ReplicatedBufferConfig{.size=size},d::DeviceLocalBufferConfig{.page_size=page,.buffer_type=BufferType::DRAM},&dev);
}
static void add_cb(Program& p,const CoreRangeSet& cs,uint32_t id,uint32_t size,DataFormat fmt) {
 CreateCircularBuffer(p,cs,CircularBufferConfig(size,{{id,fmt}}).set_page_size(id,size));
}
static uint32_t address(const Buffer& b) {require(b->address()<=UINT32_MAX,"address overflow"); return uint32_t(b->address());}
static void validate_projection(unsigned kt,unsigned nt,unsigned base,unsigned count) {
 require((kt==160 && nt==72 && base==0 && count==72)||(kt==72 && nt==160 && ((base==0 && count==110)||(base==110 && count==50))),"bad projection dimensions");
}
static std::vector<uint32_t> reader_args(uint32_t a,uint32_t b,unsigned index,unsigned kt,unsigned nt) {
 require(index<nt,"invalid output tile"); return {a,b,index,kt,nt};
}
static void project(d::MeshDevice& dev,Work& w,const std::string& path,Buffer a,Buffer b,Buffer c,unsigned kt,unsigned nt,unsigned base,unsigned count) {
 validate_projection(kt,nt,base,count);
 auto cv=cores(count); auto all=core_set(cv); auto p=CreateProgram(dev);
 add_cb(p,all,CBIndex::c_0,2048,DataFormat::Float16_b); add_cb(p,all,CBIndex::c_1,320,DataFormat::Bfp2_b); add_cb(p,all,CBIndex::c_16,2048,DataFormat::Float16_b);
 std::vector<uint32_t> ra; TensorAccessorArgs(*a).append_to(ra); TensorAccessorArgs(*b).append_to(ra);
 auto reader=CreateKernel(p,path+"/reader.cpp",all,DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
 std::vector<uint32_t> wa; TensorAccessorArgs(*c).append_to(wa);
 auto writer=CreateKernel(p,path+"/writer.cpp",all,DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
 CreateKernel(p,path+"/compute.cpp",all,ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true,.compile_args={1u,kt,1u}});
 for(unsigned i=0;i<count;++i) {SetRuntimeArgs(p,reader,cv[i],reader_args(address(a),address(b),base+i,kt,nt)); SetRuntimeArgs(p,writer,cv[i],{address(c),base+i});}
 auto stage=std::make_unique<d::MeshWorkload>(); stage->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p)); w.stages.push_back(std::move(stage));
}
static void activation(d::MeshDevice& dev,Work& w,const std::string& path) {
 auto cv=cores(72); auto all=core_set(cv); auto p=CreateProgram(dev);
 add_cb(p,all,CBIndex::c_0,2048,DataFormat::Float16_b); add_cb(p,all,CBIndex::c_1,2048,DataFormat::Float16_b); add_cb(p,all,CBIndex::c_16,2048,DataFormat::Float16_b);
 std::vector<uint32_t> ra; TensorAccessorArgs(*w.gate_out).append_to(ra); TensorAccessorArgs(*w.up_out).append_to(ra);
 auto reader=CreateKernel(p,path+"/activation_reader.cpp",all,DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
 std::vector<uint32_t> wa; TensorAccessorArgs(*w.hidden).append_to(wa);
 auto writer=CreateKernel(p,path+"/writer.cpp",all,DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
 CreateKernel(p,path+"/activation_compute.cpp",all,ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=true});
 for(unsigned i=0;i<72;++i){SetRuntimeArgs(p,reader,cv[i],{address(w.gate_out),address(w.up_out),i}); SetRuntimeArgs(p,writer,cv[i],{address(w.hidden),i});}
 auto stage=std::make_unique<d::MeshWorkload>(); stage->add_program(d::MeshCoordinateRange(dev.shape()),std::move(p)); w.stages.push_back(std::move(stage));
}
// Construct all stage programs and DRAM buffers. Keep Work alive through Finish.
[[gnu::used]] Work build(d::MeshDevice& dev,const std::string& path) {
 auto grid=dev.compute_with_storage_grid_size(); require(grid.x==11 && grid.y==10,"requires 11x10 grid");
 Work w; w.x=alloc(dev,160*2048,2048); w.g=alloc(dev,160*72*320,320); w.u=alloc(dev,160*72*320,320); w.down=alloc(dev,72*160*320,320);
 w.gate_out=alloc(dev,72*2048,2048); w.up_out=alloc(dev,72*2048,2048); w.hidden=alloc(dev,72*2048,2048); w.out=alloc(dev,160*2048,2048);
 project(dev,w,path,w.x,w.g,w.gate_out,160,72,0,72); project(dev,w,path,w.x,w.u,w.up_out,160,72,0,72); activation(dev,w,path);
 project(dev,w,path,w.hidden,w.down,w.out,72,160,0,110); project(dev,w,path,w.hidden,w.down,w.out,72,160,110,50); return w;
}
// Queue stages in program order and retain all buffers until blocking readback.
[[gnu::used]] std::vector<uint32_t> execute(d::MeshDevice& dev,Work& w,const Inputs& in) {
 require(in.x.size()==160*512 && in.gate.size()==160*72*80 && in.up.size()==160*72*80 && in.down.size()==72*160*80,"wrong input size");
 auto& q=dev.mesh_command_queue(); d::EnqueueWriteMeshBuffer(q,w.x,in.x,true); d::EnqueueWriteMeshBuffer(q,w.g,in.gate,true); d::EnqueueWriteMeshBuffer(q,w.u,in.up,true); d::EnqueueWriteMeshBuffer(q,w.down,in.down,true);
 for(auto& s:w.stages) d::EnqueueMeshWorkload(q,*s,false);
 std::vector<uint32_t> result(160*512); d::EnqueueReadMeshBuffer(q,result,w.out,true); d::Finish(q); return result;
}
}
int main(int argc, char**) { // Deliberately device-free: factory is linked, never dispatched.
 using namespace full_expert;
 if(argc!=1) return 2;
 try {
  bool seen[160]={};
  for(unsigned wave=0;wave<2;++wave) {
   unsigned base=wave*110,count=wave?50:110; validate_projection(72,160,base,count);
   auto c=cores(count);
   for(unsigned i=0;i<count;++i) {
    auto args=reader_args(100,200,base+i,72,160);
    require(c[i].x==i%11 && c[i].y==i/11 && args==std::vector<uint32_t>({100,200,base+i,72,160}),"mapping mismatch");
    require(!seen[base+i],"duplicate tile"); seen[base+i]=true;
   }
  }
  for(bool x:seen) require(x,"missing tile");
  validate_projection(160,72,0,72);
  bool rejected=false; try { validate_projection(72,160,110,51); } catch(const std::runtime_error&) { rejected=true; }
  require(rejected,"invalid wave accepted");
  return 0;
 } catch(...) { return 1; }
}
