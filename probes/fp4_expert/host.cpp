#include "backend.hpp"
#include "kernels/bridge.hpp"
#include <chrono>
#ifdef EXPERT_ENABLE_PHYSICAL
#include "factory.hpp"
#endif

namespace expert {
constexpr std::array arms{"resident","staged"};
Words convert(const Words& src, bool expand) {
    const unsigned stride=expand?128:512;
    need(!src.empty() && src.size()%stride==0,"partial tile");
    Words dst(src.size()/stride*(expand?512:128),0xffffffffu);
    for(size_t t=0;t<src.size()/stride;++t) {
        bridge::faces([&](unsigned s,unsigned f){
            const size_t a=t*128+s/4,b=t*512+f/4;
            std::copy_n(src.begin()+(expand?a:b),64,dst.begin()+(expand?b:a));
        });
        if(expand) bridge::padding([&](unsigned f){std::fill_n(dst.begin()+t*512+f/4,64,0u);});
    }
    return dst;
}
}
#include "cpu.hpp"
#include "../expert_staged/staging.hpp"
namespace expert {
void validate(const Readback& resident,const Readback& staged,const Fixture& f,unsigned rows) {
    need(resident==staged,"compact stage bit mismatch");
    for(auto arm:{&resident,&staged}) {
        Readback full;
        for(size_t i=0;i<stages.size();++i) full[i]=convert((*arm)[i],true);
        need(compare(full,f,rows),"packed stage validation failed");
    }
}
void offline(const fs::path& path) {
    for(auto bits:{0x3f808000u,0x3f818000u,0x3f808001u,0xbf817fffu,0xbf818000u}) {
        unsigned hi=bits>>16,lo=bits&65535;
        need(round_bf16(std::bit_cast<float>(bits))==hi+(lo>32768 || (lo==32768 && (hi&1))),"BF16 RNE mismatch");
    }
    for(unsigned rows:{1u,8u,2u,4u}) {
        auto f=load(path,rows);
        need(untilize(f.x,model)==input_logical(bf16_le(verified(path,"input-r"+std::to_string(rows)+".bf16")),rows),"upload layout");
        auto reject_page=[](unsigned exponent,unsigned code){
            Bytes page(bfp_page); page[0]=exponent; page[64]=code;
            try {packed_weights(page,1);} catch(const std::runtime_error&) {return;}
            throw std::runtime_error("malformed BFP_B page accepted");
        };
        reject_page(255,1); reject_page(0,1); reject_page(120,sign_bit);
        Lane lane(f,rows);
        lane.poison(); lane.pack();
        auto input=convert(f.x,false);
        need(lane.tx==input,"staged input mismatch");
        cpu_chain(lane.tx,f,rows);
        Readback raw;
        for(size_t i=0;i<stages.size();++i) raw[i]=convert(tilize(f.refs[i],stages[i].width),false);
        validate(raw,raw,f,rows);
        lane.set_reference(raw.back());
        lane.rx=raw.back(); lane.scatter_result(); lane.check(input,raw.back());
        auto reject=[](auto test){
            try {test();} catch(const std::runtime_error&) {return;}
            throw std::runtime_error("corruption not rejected");
        };
        auto check=[&]{lane.check(input,raw.back());};
        for(auto i:{0u,lane.row[0]*model,unsigned(lane.scatter.size()-1)}) {
            float old=lane.scatter[i]; lane.scatter[i]=123456.f; reject(check); lane.scatter[i]=old;
        }
        lane.tx.back()^=1; reject(check); lane.tx.back()^=1;
        lane.rx.back()^=1; reject(check); lane.rx.back()^=1;
        auto bad=raw;
        for(auto& stage:bad) {
            stage.back()^=1; reject([&]{validate(raw,bad,f,rows);}); stage.back()^=1;
        }
        lane.poison(); reject(check);
        // Exercise the gather path with nonzero low mantissa bits too.
        lane.source[Lane::tok[0]*model]=std::bit_cast<float>(0x3f818000u);
        lane.pack(); need(uint16_t(lane.tx[0])==0x3f82,"gather did not round");
    }
    std::cout<<"4 staged CPU fixtures, RNE, scatter and stage parity passed; 52 negatives rejected\n";
}
#ifdef EXPERT_ENABLE_PHYSICAL
struct Backend : MetalBackend {
    unsigned rows;
    std::string path;
    full_expert::Work staged{};
    Words input;
    Lane lane;
    Readback peer{},saved{},poison{};
    Backend(ChipId id,const Fixture& f,const fs::path& kernels,const fs::path& candidate,unsigned r):
        MetalBackend{id,f,kernels.string()},rows(r),path(candidate.string()),input(convert(f.x,false)),lane(f,r) {}
    [[gnu::used]] void build() {
        need(dev->arch()==tt::ARCH::BLACKHOLE && dev->shape()==d::MeshShape(1,1),"wrong mesh");
        // Same live grid checks as MetalBackend::build, but construct only M8 programs.
        need(dev->compute_with_storage_grid_size() == CoreCoord(gx, gy), "live grid differs from approved 11x10");
        const auto& ids = dev->get_sub_device_ids();
        need(ids.size() == 1, "expected a single compute sub-device");
        const auto available = dev->worker_cores(HalProgrammableCoreType::TENSIX, ids.front());
        need(available.num_cores() == cores && dev->num_worker_cores(HalProgrammableCoreType::TENSIX, ids.front()) == cores,
             "live TENSIX worker count is not 110");
        std::set<std::pair<unsigned, unsigned>> translated;
        for (const auto& logical : full_expert::cores(cores)) {
            need(available.contains(logical), "planned worker absent from live TENSIX range");
            const auto virt = dev->worker_core_from_logical_core(logical);
            need(translated.emplace(virt.x, virt.y).second && dev->logical_core_from_worker_core(virt) == logical,
                 "invalid live logical/translated worker mapping");
        }
        std::cout << "live grid verified: 11x10 (110 distinct TENSIX workers; 110+50 down waves)\n";
        full_expert::Work weights;
        for(auto* b:{&weights.g,&weights.u,&weights.down}) *b=full_expert::alloc(*dev,160*72*bfp_page,bfp_page);
        work=full_expert::build_small(*dev,weights,path,kernels);
        staged=full_expert::build_small(*dev,weights,path,kernels);
        need(work.stages.size()==5 && staged.stages.size()==5,"missing M8 stage");
        for(size_t i=0;i<stages.size();++i) {
            const auto n=stages[i].width*8/2;
            raw[i].resize(n); peer[i].resize(n); poison[i].assign(n,0x7fc07fc0u);
        }
        std::cout<<"expert: two five-workload M8 chains (HiFi4, FP32 destination, BF16 stage boundaries)\n";
        std::cout<<"expert FP4 "<<ENCODER<<" BFP"<<bits<<"_B "<<bfp_page<<" M8 group8 depth8 full activation bridge rows="<<rows<<'\n';
    }
    void release_work() noexcept {
        {auto releasing=std::exchange(staged,full_expert::Work{});}
        MetalBackend::release_work();
    }
    void transfer(bool read,std::string phase="") {
        auto& q=dev->mesh_command_queue();
        if(!read) d::EnqueueWriteMeshBuffer(q,staged.x,poison.back(),true);
        for(unsigned a:{0,1}) {
            auto& w=a?staged:work;
            std::array buffers{w.gate_out,w.up_out,w.hidden,w.out};
            for(size_t i=0;i<stages.size();++i) {
                if(!read) {d::EnqueueWriteMeshBuffer(q,buffers[i],poison[i],true); continue;}
                auto& v=(a?peer:raw)[i];
                d::EnqueueReadMeshBuffer(q,v,buffers[i],true);
                std::ofstream out(phase+"-"+arms[a]+"-"+stages[i].name+".bf16",std::ios::binary);
                out.write(reinterpret_cast<const char*>(v.data()),v.size()*4); out.close();
                need(bool(out),"readback save failed");
            }
        }
        if(read) {
            std::cout<<phase<<" readbacks resident staged\n";
            validate(raw,peer,fixture,rows);
            if(phase=="pre") {saved=raw; lane.set_reference(saved.back());}
            else need(saved==raw,"pre/post drift");
            lane.check(input,raw.back());
            std::ofstream out(phase+"-scatter.f32",std::ios::binary);
            out.write(reinterpret_cast<const char*>(lane.scatter.data()),lane.scatter.size()*4); out.close();
            need(bool(out),"scatter save failed");
            std::cout<<phase<<" parity PASS\n";
        }
    }
    [[gnu::used]] void submit() {
        auto& q=dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q,work.x,input,true);
        d::EnqueueWriteMeshBuffer(q,work.g,fixture.gate,true);
        d::EnqueueWriteMeshBuffer(q,work.u,fixture.up,true);
        d::EnqueueWriteMeshBuffer(q,work.down,fixture.down,true);
        unsigned checked=0;
        auto time=[&](unsigned a){
            auto& list=(a?staged:work).stages;
            if(a) lane.poison();
            auto start=std::chrono::steady_clock::now();
            if(a) {
                lane.pack();
                d::EnqueueWriteMeshBuffer(q,staged.x,lane.tx,true);
            }
            for(auto& s:list) d::EnqueueMeshWorkload(q,*s,false);
            if(a) {
                d::EnqueueReadMeshBuffer(q,lane.rx,staged.out,true);
                lane.scatter_result();
            } else d::Finish(q);
            auto end=std::chrono::steady_clock::now();
            if(a && !saved.back().empty()) {lane.check(input,saved.back()); ++checked;}
            return std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        };
        transfer(false);
        std::array first{time(0),time(1)};
        transfer(true,"pre");
        for(unsigned i=0;i<10;++i) {time(i%2); time(1-i%2);}
        std::array<std::array<int64_t,200>,2> ns{};
        for(unsigned i=0;i<200;++i) {
            if(i==199) transfer(false);
            for(unsigned a:{i%2,1-i%2}) ns[a][i]=time(a);
        }
        std::ofstream trace("paired-ns.csv"); trace<<"trial,resident,staged\n";
        for(unsigned i=0;i<200;++i) trace<<i<<','<<ns[0][i]<<','<<ns[1][i]<<'\n';
        trace.close(); need(bool(trace),"trace save failed");
        transfer(true,"post");
        need(checked==210,"missing timed checks");
        std::cout<<"staged pack/read/scatter intact first=1 warmups=10 samples=200\n";
        for(unsigned a:{0,1}) {
            auto& v=ns[a]; std::sort(v.begin(),v.end());
            std::cout<<arms[a]<<" first_ns="<<first[a]<<" warmups=10 samples=200 p50_ns="<<v[99]
                     <<" p95_ns="<<v[189]<<" p99_ns="<<v[197]<<'\n';
        }
    }
};
#endif
}
int main(int argc,char** argv) {
    using namespace expert;
    std::cout<<std::unitbuf;
    try {
#ifndef EXPERT_ENABLE_PHYSICAL
        if(argc==3 && std::string_view(argv[1])=="--offline-check") {core_dump_guard();offline(argv[2]);return 0;}
        std::cerr<<"physical execution disabled in offline build\n";return 2;
#else
        static_assert(std::endian::native==std::endian::little);
        core_dump_guard();
        need(argc==7 && std::string_view(argv[5])=="11x10" && std::string_view(argv[6])=="--physical-authorized","wrong invocation");
        const auto rows=rows_arg(argv[1]); need(rows<=8,"unsupported M8 rows");
        const fs::path path=argv[2],frozen=argv[3],candidate=argv[4];
        for(auto& dir:{path,frozen,candidate}) need(dir==fs::canonical(dir) && fs::is_directory(dir),"bad directory");
        auto token=std::getenv("FP4_EXPERT_NAMESPACE"), cuda=std::getenv("CUDA_VISIBLE_DEVICES");
        need(token && std::string_view(token)=="T145-one-node-checked" && cuda && !*cuda,"requires mount wrapper");
        verify_plan();verify_kernels(frozen);
        for(auto name:{"bridge.hpp","bridge_reader.cpp","bridge_writer.cpp","compute_g8d8.cpp","compute_impl.hpp",
                       "protocol.hpp","reader_g8d8.cpp","reader_impl.hpp","writer8.cpp"}) (void)verified(candidate,name);
        need(false,"T145 compile/link only; separate review and supervisor required");
        auto f=load(path,rows);verify_upload_layout(f,path,rows);
        auto id=gated_chip();need(id==0,"unexpected logical id");
        Backend backend{id,f,frozen,candidate,rows};run_session(backend);
        return 0;
#endif
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
    catch(...) {std::cerr<<"unknown error\n";return 1;}
}
