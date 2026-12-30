// SPDX-License-Identifier: Apache-2.0
// Offline build compiles the complete program factory, but cannot dispatch it.
#include <tt-metalium/workload/legacy/host_api.hpp>
#include <tt-metalium/execution/distributed.hpp>
#include <tt-metalium/discovery/cluster.hpp>
#include <tt-umd/cluster_descriptor.hpp>
#include <tt-metalium/mesh/legacy/device.hpp>
#include <tt-metalium/workload/legacy/tensor_accessor_args.hpp>
#include <tt-metalium/data_formats/bfloat16.hpp>
#include <tt-metalium/data_formats/tilize_utils.hpp>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
using namespace tt;
using namespace tt::tt_metal;
constexpr uint32_t KT=160, NT=72, TILE=1024;
constexpr std::string_view TARGET="0000:19:00.0";
static void require(bool x,const char* m) { if(!x) throw std::runtime_error(m); }
static std::vector<uint8_t> read_bytes(const std::filesystem::path& p,size_t n) {
    std::ifstream f(p,std::ios::binary|std::ios::ate); require(bool(f)&&f.tellg()==std::streamoff(n),"wrong fixture size or missing file");
    f.seekg(0); std::vector<uint8_t> b(n); f.read(reinterpret_cast<char*>(b.data()),n); require(bool(f),"fixture short read"); return b;
}
static std::vector<uint32_t> words(const std::vector<uint8_t>& v) {
    require(v.size()%4==0,"unaligned byte length"); std::vector<uint32_t>w(v.size()/4);
    for(size_t i=0;i<w.size();++i) for(unsigned j=0;j<4;++j) w[i]|=uint32_t(v[4*i+j])<<(8*j); return w;
}
static uint16_t u16(const uint8_t* p) { return uint16_t(p[0])|(uint16_t(p[1])<<8); }
static void dumps_off() {
    rlimit lim{0,0}; require(!setrlimit(RLIMIT_CORE,&lim)&&!prctl(PR_SET_DUMPABLE,0L,0L,0L,0L)&&!getrlimit(RLIMIT_CORE,&lim)&&lim.rlim_cur==0&&lim.rlim_max==0&&prctl(PR_GET_DUMPABLE,0L,0L,0L,0L)==0,"core dump suppression failed");
}
static ChipId target(const umd::ClusterDescriptor& d) {
    const auto& b=d.get_chip_pci_bdfs(); const auto& m=d.get_chips_with_mmio();
    require(d.get_arch()==tt::ARCH::BLACKHOLE&&d.get_number_of_chips()==1&&b.size()==1&&m.size()==1&&b.begin()->second==TARGET&&m.contains(b.begin()->first),"descriptor does not contain exactly reserved Blackhole PCI BDF"); return b.begin()->first;
}
struct Fixture { std::vector<uint32_t> a,b,control; std::vector<float> expected; };
static Fixture fixtures(const std::filesystem::path& dir,unsigned rows) {
    auto av=read_bytes(dir/("input-r"+std::to_string(rows)+".bf16"),KT*2048);
    auto bv=read_bytes(dir/"gate.bfp2",KT*NT*320);
    auto ev=read_bytes(dir/("oracle-packed-r"+std::to_string(rows)+".f32"),32*2304*4);
    Fixture f; f.a.reserve(KT*512); f.b=words(bv); f.control.resize(KT*NT*512); f.expected.resize(32*2304);
    for(unsigned t=0;t<KT;++t) {
        std::vector<bfloat16> tile(TILE);
        for(unsigned i=0;i<TILE;++i) { uint16_t v=u16(&av[2*(t*TILE+i)]); require((v&0x7f80)!=0x7f80,"nonfinite activation"); if(i/32>=rows) require((v&0x7fff)==0,"activation padding is nonzero"); tile[i]=std::bit_cast<bfloat16>(v); }
        auto face=tilize_nfaces(tile,32,32); require(face.size()==TILE,"bad tilize size");
        for(unsigned r=0;r<32;++r) for(unsigned c=0;c<32;++c) { auto pos=(2*(r/16)+c/16)*256+(r%16)*16+c%16; require(std::bit_cast<uint16_t>(face[pos])==std::bit_cast<uint16_t>(tile[r*32+c]),"bad activation face order"); }
        for(unsigned i=0;i<TILE;i+=2) f.a.push_back(uint32_t(std::bit_cast<uint16_t>(face[i]))|(uint32_t(std::bit_cast<uint16_t>(face[i+1]))<<16));
    }
    // BFP2 groups are already in face order; convert each decoded value to BF16.
    for(unsigned page=0;page<KT*NT;++page) for(unsigned i=0;i<TILE;++i) {
        const uint8_t* p=bv.data()+page*320; unsigned e=p[i/16], code=(p[64+i/4]>>(2*(i%4)))&3;
        require(code!=2&&e!=255,"invalid packed gate"); uint16_t v=code==0?0:uint16_t((e<<7)|(code==3?0x8000:0));
        f.control[page*512+i/2]|=uint32_t(v)<<(16*(i%2));
    }
    for(unsigned i=0;i<f.expected.size();++i) { uint32_t bits=uint32_t(ev[4*i])|(uint32_t(ev[4*i+1])<<8)|(uint32_t(ev[4*i+2])<<16)|(uint32_t(ev[4*i+3])<<24); f.expected[i]=std::bit_cast<float>(bits); require(std::isfinite(f.expected[i]),"nonfinite oracle"); if(i/2304>=rows) require(f.expected[i]==0,"oracle padding nonzero"); }
    return f;
}
static std::vector<CoreCoord> cores(uint32_t gx,uint32_t gy) {
    require(gx&&gy&&uint64_t(gx)*gy>=NT,"grid has fewer than 72 workers"); std::vector<CoreCoord> v; std::set<std::pair<uint32_t,uint32_t>> seen;
    for(uint32_t n=0;n<NT;++n) { uint32_t x=n%gx,y=n/gx; require(y<gy&&seen.emplace(x,y).second,"bad worker mapping"); v.emplace_back(x,y); } return v;
}
// Retained in the offline executable even though dispatch is disabled: build and link
// exercise all host API usage. Device JIT and actual semantics remain unverified.
[[gnu::used]] static std::vector<bfloat16> run(const std::shared_ptr<distributed::MeshDevice>& dev,const Fixture& f,bool mixed,const std::string& kernels) {
    auto grid=dev->compute_with_storage_grid_size(); auto cs=cores(grid.x,grid.y); std::vector<CoreRange> ranges; for(auto c:cs) ranges.emplace_back(c,c); CoreRangeSet all(std::move(ranges)); require(all.num_cores()==NT,"bad core set");
    auto& cq=dev->mesh_command_queue(); distributed::MeshWorkload workload; auto range=distributed::MeshCoordinateRange(dev->shape()); Program p=CreateProgram(*dev);
    auto alloc=[&](uint32_t size,uint32_t page) { return distributed::MeshBuffer::create(distributed::ReplicatedBufferConfig{.size=size},distributed::DeviceLocalBufferConfig{.page_size=page,.buffer_type=BufferType::DRAM},dev.get()); };
    auto A=alloc(KT*2048,2048), B=alloc(KT*NT*(mixed?320:2048),mixed?320:2048), C=alloc(NT*2048,2048);
    auto cb=[&](uint32_t id,uint32_t size,DataFormat fmt) { CreateCircularBuffer(p,all,CircularBufferConfig(size,{{id,fmt}}).set_page_size(id,size)); };
    cb(CBIndex::c_0,2048,DataFormat::Float16_b); cb(CBIndex::c_1,mixed?320:2048,mixed?DataFormat::Bfp2_b:DataFormat::Float16_b); cb(CBIndex::c_16,2048,DataFormat::Float16_b);
    std::vector<uint32_t> ra; TensorAccessorArgs(*A).append_to(ra); TensorAccessorArgs(*B).append_to(ra);
    auto reader=CreateKernel(p,kernels+"/reader.cpp",all,DataMovementConfig{.processor=DataMovementProcessor::RISCV_1,.noc=NOC::RISCV_1_default,.compile_args=ra});
    std::vector<uint32_t> wa; TensorAccessorArgs(*C).append_to(wa); auto writer=CreateKernel(p,kernels+"/writer.cpp",all,DataMovementConfig{.processor=DataMovementProcessor::RISCV_0,.noc=NOC::RISCV_0_default,.compile_args=wa});
    CreateKernel(p,kernels+"/compute.cpp",all,ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=false,.compile_args={1,KT,1}});
    require(A->address()<=UINT32_MAX&&B->address()<=UINT32_MAX&&C->address()<=UINT32_MAX,"DRAM address exceeds uint32");
    for(uint32_t nt=0;nt<NT;++nt) { SetRuntimeArgs(p,reader,cs[nt],{uint32_t(A->address()),uint32_t(B->address()),nt}); SetRuntimeArgs(p,writer,cs[nt],{uint32_t(C->address()),nt}); }
    distributed::EnqueueWriteMeshBuffer(cq,A,f.a,true); distributed::EnqueueWriteMeshBuffer(cq,B,mixed?f.b:f.control,true); workload.add_program(range,std::move(p));
    std::cout<<"enqueue workload\n"; distributed::EnqueueMeshWorkload(cq,workload,false); std::vector<uint32_t> out(NT*512); distributed::EnqueueReadMeshBuffer(cq,out,C,true); distributed::Finish(cq);
    std::vector<bfloat16> logical(32*2304);
    for(uint32_t nt=0;nt<NT;++nt) { std::vector<bfloat16> tile(TILE); for(unsigned i=0;i<TILE;++i) tile[i]=std::bit_cast<bfloat16>(uint16_t(out[nt*512+i/2]>>(16*(i%2)))); auto row=untilize_nfaces(tile,32,32); require(row.size()==TILE,"bad output untilize"); for(unsigned r=0;r<32;++r) for(unsigned c=0;c<32;++c) logical[r*2304+nt*32+c]=row[r*32+c]; }
    return logical;
}
[[gnu::used]] static bool compare(const std::vector<bfloat16>& got,const std::vector<float>& ref,unsigned rows,const char* label) {
    double err2=0,ref2=0,maxabs=0; size_t nonfinite=0,padding=0;
    for(size_t i=0;i<ref.size();++i) { double x=float(got[i]),y=ref[i]; if(!std::isfinite(x)) { ++nonfinite; continue; } if(i/2304>=rows) { if(x!=0) ++padding; continue; } double d=x-y; err2+=d*d; ref2+=y*y; maxabs=std::max(maxabs,std::abs(d)); }
    double rel=ref2?sqrt(err2/ref2):(err2?INFINITY:0); std::cout<<label<<" relative_l2="<<rel<<" max_abs="<<maxabs<<" nonfinite="<<nonfinite<<" padding_nonzero="<<padding<<'\n'; return !nonfinite&&!padding&&rel<=0.10&&maxabs<=0.75;
}
int main(int argc,char** argv) {
    const bool offline=(argc==7||argc==8)&&std::string_view(argv[5])=="--check-descriptor";
    const bool physical=argc==6&&std::string_view(argv[5])=="--physical-authorized";
#ifndef T023_ENABLE_PHYSICAL
    if(physical) { std::cerr<<"physical execution disabled in offline build\n"; return 2; }
#endif
    if(!offline&&!physical) { std::cerr<<"usage: metal_host {1|2|4|8|32} fixture-dir /absolute/kernels GRID_XxGRID_Y --check-descriptor saved.yaml\n"; return 2; }
    std::cout<<std::unitbuf;
    try {
        dumps_off(); std::string rs=argv[1]; require(rs=="1"||rs=="2"||rs=="4"||rs=="8"||rs=="32","unsupported row count"); unsigned rows=std::stoul(rs);
        std::filesystem::path dir=argv[2],kernels=argv[3]; require(dir.is_absolute()&&kernels.is_absolute(),"fixture and kernel paths must be absolute"); for(const char* n:{"reader.cpp","writer.cpp","compute.cpp"}) require(std::filesystem::is_regular_file(kernels/n),"missing kernel");
        std::string g=argv[4]; size_t x=g.find('x'); require(x!=std::string::npos,"grid must be XxY"); size_t a=0,b=0; auto gx=std::stoul(g.substr(0,x),&a),gy=std::stoul(g.substr(x+1),&b); require(a==x&&b==g.size()-x-1&&gx<=1024&&gy<=1024,"invalid grid"); auto mapped=cores(gx,gy); require(mapped.size()==72,"bad mapping");
        auto f=fixtures(dir,rows);
        if(offline) {
            if(argc==8) { auto expected_control=words(read_bytes(argv[7],KT*NT*2048)); require(expected_control==f.control,"BF16 control decoder mismatch"); std::cout<<"full BF16 control comparison passed\n"; }
            std::vector<bfloat16> face(TILE); for(unsigned i=0;i<TILE;++i) face[i]=std::bit_cast<bfloat16>(uint16_t(i));
            auto row=untilize_nfaces(face,32,32); require(row.size()==TILE,"bad output untilize size");
            for(unsigned r=0;r<32;++r) for(unsigned c=0;c<32;++c) { unsigned pos=(2*(r/16)+c/16)*256+(r%16)*16+c%16; require(std::bit_cast<uint16_t>(row[r*32+c])==pos,"bad output untilize order"); }
            std::vector<bfloat16> zero(32*2304); std::vector<float> expected(32*2304); require(compare(zero,expected,rows,"comparison-zero"),"comparison zero test failed");
            zero[0]=bfloat16(1.0f); require(!compare(zero,expected,rows,"comparison-fault"),"comparison failed to detect fault");
            zero[0]=std::bit_cast<bfloat16>(uint16_t(0x7f80)); require(!compare(zero,expected,rows,"comparison-nonfinite"),"comparison missed nonfinite");
            if(rows<32) { zero[0]=bfloat16(0.0f); zero[rows*2304]=bfloat16(1.0f); require(!compare(zero,expected,rows,"comparison-padding-fault"),"comparison missed padding fault"); }
            auto d=umd::ClusterDescriptor::create_from_yaml(argv[6]); auto id=target(*d); std::cout<<"offline fixtures/face/untilize/comparison/grid/descriptor passed rows="<<rows<<" logical="<<id<<'\n'; return 0;
        }
#ifdef T023_ENABLE_PHYSICAL
        const char* visible=std::getenv("TT_VISIBLE_DEVICES"); require(visible&&visible==TARGET&&!std::getenv("TT_METAL_SIMULATOR")&&!std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH")&&!std::getenv("TT_METAL_EMULE_MODE"),"physical runtime and exact BDF required");
        std::cout<<"begin physical discovery\n"; require(GetNumAvailableDevices()==1&&GetNumPCIeDevices()==1,"expected one PCIe device"); auto path=SerializeClusterDescriptor(); auto d=umd::ClusterDescriptor::create_from_yaml(path); auto id=target(*d);
        auto dev=distributed::MeshDevice::create_unit_mesh(id); bool pass=false,closed=false;
        try { auto actual_grid=dev->compute_with_storage_grid_size(); require(actual_grid.x==gx&&actual_grid.y==gy,"live grid differs from approved grid"); auto control=run(dev,f,false,kernels.string()); pass=compare(control,f.expected,rows,"BF16 control"); if(pass) { auto packed=run(dev,f,true,kernels.string()); pass=compare(packed,f.expected,rows,"BFP2_B"); } else std::cout<<"control failed; packed skipped\n"; distributed::Finish(dev->mesh_command_queue()); }
        catch(...) { try { closed=dev->close(); std::cout<<"exception close="<<closed<<'\n'; } catch(...) { std::cerr<<"exception close failed\n"; } dev.reset(); throw; }
        closed=dev->close(); std::cout<<"explicit close="<<closed<<'\n'; dev.reset(); std::cout<<"mesh wrapper released\n"; return pass&&closed?0:1;
#else
        return 2;
#endif
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
