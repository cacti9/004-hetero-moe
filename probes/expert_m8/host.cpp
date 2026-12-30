#define main t031_unused_main
#include "../expert_host/host.cpp"
#undef main
#include "kernels/bridge.hpp"
#include <chrono>
#ifdef EXPERT_ENABLE_PHYSICAL
#include "factory.hpp"
#endif

namespace expert {
constexpr std::array arms{"m32","m8"};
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
namespace expert {
void validate(const Readback& full,const Readback& small,const Fixture& f,unsigned rows) {
    Readback restored;
    for(size_t i=0;i<stages.size();++i) {
        restored[i]=convert(small[i],true);
        need(convert(full[i],false)==small[i],"M32/M8 stage bit mismatch");
    }
    need(compare(full,f,rows) && compare(restored,f,rows),"packed stage validation failed");
}
void offline(const fs::path& path) {
    verify_plan();
    for (unsigned rows:{1u,8u,2u,4u}) {
        auto f=load(path,rows); verify_upload_layout(f,path,rows);
        auto small=convert(f.x,false);
        for(unsigned t=0;t<160;++t) for(unsigned r=0;r<8;++r) for(unsigned c=0;c<32;++c) {
            auto a=t*128+(c/16)*64+r*8+(c%16)/2;
            auto b=t*512+face_index(r,c)/2;
            need(small[a]==f.x[b],"compact input mismatch");
        }
        cpu_chain(small,f,rows);
        Readback full,mini;
        for(size_t i=0;i<stages.size();++i) {
            full[i]=tilize(f.refs[i],stages[i].width);
            mini[i]=convert(full[i],false);
            auto back=untilize(convert(mini[i],true),stages[i].width);
            for(size_t j=0;j<back.size();++j)
                need(back[j]==(j<8*stages[i].width?f.refs[i][j]:0),"bridge mismatch");
        }
        validate(full,mini,f,rows);
        for(size_t i=0;i<stages.size();++i) {
            mini[i].back()^=1;
            bool refused=false;
            try {validate(full,mini,f,rows);} catch(const std::runtime_error&) {refused=true;}
            need(refused,"peer mismatch missed"); mini[i].back()^=1;
            auto logical=f.refs[i]; logical[rows*stages[i].width]=1;
            need(!measure(logical,f.refs[i],stages[i].width,rows).pass(stages[i]),"padding missed");
            logical=f.refs[i]; logical.front()=0x7fc0;
            need(!measure(logical,f.refs[i],stages[i].width,rows).pass(stages[i]),"NaN missed");
        }
    }
    std::cout<<"4 pinned CPU fixtures, bridge and all stage checks passed; 48 negative checks passed\n";
}
#ifdef EXPERT_ENABLE_PHYSICAL
struct Backend : MetalBackend {
    unsigned rows;
    std::string path;
    full_expert::Work mini{};
    Words input;
    Readback compact{},saved{};
    std::array<Readback,2> poison;
    Backend(ChipId id,const Fixture& f,const fs::path& kernels,const fs::path& candidate,unsigned r):
        MetalBackend{id,f,kernels.string()},rows(r),path(candidate.string()),input(convert(f.x,false)) {}
    void build() {
        need(dev->arch()==tt::ARCH::BLACKHOLE && dev->shape()==d::MeshShape(1,1),"wrong mesh");
        MetalBackend::build();
        mini=full_expert::build_small(*dev,work,path,kernels);
        need(mini.stages.size()==5,"missing M8 stage");
        for(size_t i=0;i<stages.size();++i) {
            compact[i].resize(raw[i].size()/4);
            for(unsigned a:{0,1}) poison[a][i].assign((a?compact:raw)[i].size(),0x7fc07fc0u);
        }
        std::cout<<"expert M8 group8 depth8 full activation bridge rows="<<rows<<'\n';
    }
    void release_work() noexcept {
        {auto releasing=std::exchange(mini,full_expert::Work{});}
        MetalBackend::release_work();
    }
    void transfer(bool read,std::string phase="") {
        auto& q=dev->mesh_command_queue();
        for(unsigned a:{0,1}) {
            auto& w=a?mini:work;
            std::array buffers{w.gate_out,w.up_out,w.hidden,w.out};
            for(size_t i=0;i<stages.size();++i) {
                if(!read) {d::EnqueueWriteMeshBuffer(q,buffers[i],poison[a][i],true); continue;}
                auto& v=(a?compact:raw)[i];
                d::EnqueueReadMeshBuffer(q,v,buffers[i],true);
                std::ofstream out(phase+"-"+arms[a]+"-"+stages[i].name+".bf16",std::ios::binary);
                out.write(reinterpret_cast<const char*>(v.data()),v.size()*4); out.close();
                need(bool(out),"readback save failed");
            }
        }
        if(read) {
            std::cout<<phase<<" readbacks M32 M8\n";
            validate(raw,compact,fixture,rows);
            if(phase=="pre") saved=raw;
            else need(saved==raw,"pre/post drift");
            std::cout<<phase<<" parity PASS\n";
        }
    }
    void submit() {
        auto& q=dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q,work.x,fixture.x,true);
        d::EnqueueWriteMeshBuffer(q,mini.x,input,true);
        d::EnqueueWriteMeshBuffer(q,work.g,fixture.gate,true);
        d::EnqueueWriteMeshBuffer(q,work.u,fixture.up,true);
        d::EnqueueWriteMeshBuffer(q,work.down,fixture.down,true);
        auto time=[&](unsigned a){
            auto& list=(a?mini:work).stages;
            auto start=std::chrono::steady_clock::now();
            for(auto& s:list) d::EnqueueMeshWorkload(q,*s,false);
            d::Finish(q);
            return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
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
        std::ofstream trace("paired-ns.csv"); trace<<"trial,m32,m8\n";
        for(unsigned i=0;i<200;++i) trace<<i<<','<<ns[0][i]<<','<<ns[1][i]<<'\n';
        trace.close(); need(bool(trace),"trace save failed");
        transfer(true,"post");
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
        auto token=std::getenv("EXPERT_M8_NAMESPACE"), cuda=std::getenv("CUDA_VISIBLE_DEVICES");
        need(token && std::string_view(token)=="T074-one-node-checked" && cuda && !*cuda,"requires mount wrapper");
        verify_plan();verify_kernels(frozen);
        auto f=load(path,rows);verify_upload_layout(f,path,rows);
        auto id=gated_chip();need(id==0,"unexpected logical id");
        Backend backend{id,f,frozen,candidate,rows};run_session(backend);
        return 0;
#endif
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
    catch(...) {std::cerr<<"unknown error\n";return 1;}
}
