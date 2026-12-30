#pragma once
// Frozen T030 geometry and allocation helpers; no M32 programs.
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
 require(page != 0 && size % page == 0, "invalid DRAM page geometry");
 auto buffer = d::MeshBuffer::create(d::ReplicatedBufferConfig{.size=size},d::DeviceLocalBufferConfig{.page_size=page,.buffer_type=BufferType::DRAM},&dev);
 require(buffer && buffer->size() == size && buffer->device_local_size() == size &&
             buffer->page_size() == page && buffer->num_pages() == size / page,
         "mesh buffer allocation does not match fixture geometry");
 return buffer;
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
} // namespace full_expert
