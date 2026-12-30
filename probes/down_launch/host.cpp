// Link-only for preparation. Discovery is reachable only through the guarded
// physical build, with fixed arguments, namespace and file digests.
#include "../expert_bfp8/backend.hpp"
#include "../down_handoff/factory.cpp"
#include "protocol.hpp"
#include <chrono>
#include <cstring>

namespace expert {
Words words(const Bytes& bytes) {
    need(bytes.size()%4==0,"unaligned payload");
    Words v(bytes.size()/4);
    std::memcpy(v.data(),bytes.data(),bytes.size()); return v;
}
struct Backend : MetalBackend {
    down_reuse::Pair pair{};
    const Words& oracle;
    Words sentinel=Words(160*128,0x7fc17fc1u), result=Words(160*128);
    unsigned checked=0;
    Backend(ChipId id,const Fixture& f,const std::string& root,const Words& ref)
        : MetalBackend{id,f,root},oracle(ref) {}
    void build() {
        need(dev->arch()==tt::ARCH::BLACKHOLE && dev->shape()==d::MeshShape(1,1),"wrong mesh");
        need(dev->compute_with_storage_grid_size()==CoreCoord(gx,gy),"unexpected grid");
        const auto& ids=dev->get_sub_device_ids();
        need(ids.size()==1,"expected one compute sub-device");
        const auto available=dev->worker_cores(HalProgrammableCoreType::TENSIX,ids.front());
        need(available.num_cores()==cores && dev->num_worker_cores(HalProgrammableCoreType::TENSIX,ids.front())==cores,
             "wrong live worker count");
        std::set<std::pair<unsigned,unsigned>> translated;
        for(auto logical:full_expert::cores(cores)) {
            need(available.contains(logical),"missing worker");
            auto v=dev->worker_core_from_logical_core(logical);
            need(translated.emplace(v.x,v.y).second && dev->logical_core_from_worker_core(v)==logical,"worker translation");
        }
        std::cout<<"live grid verified: 11x10 (110 distinct TENSIX workers; 110+50 down waves)\n";
        pair=down_handoff::build(*dev,kernels);
        need(pair.waves.size()==2 && pair.reuse.size()==1,"bad workload counts");
        std::cout<<"down T136 waves=2 reuse=1 BFP8_B 1088 M8 K2304 group8 depth8 HiFi4 FP32 SyncHalf tail=2\n";
    }
    void release_work() noexcept {
        { auto releasing=std::exchange(pair,down_reuse::Pair{}); }
        MetalBackend::release_work();
    }
    void read(unsigned a,std::string_view phase,bool is_poison) {
        std::fill(result.begin(),result.end(),is_poison?0u:0x7fc17fc1u);
        d::EnqueueReadMeshBuffer(dev->mesh_command_queue(),result,pair.out,true);
        need(result==(is_poison?sentinel:oracle),"poison or exact packed parity failure");
        if(phase.empty())return;
        std::string label=std::string(phase)+"-"+timing::names[a]+(is_poison?"-poison":"-output");
        std::ofstream save(label+".bf16",std::ios::binary);
        save.write(reinterpret_cast<const char*>(result.data()),result.size()*4); save.close();
        need(bool(save),"snapshot write failed");
        std::cout<<label<<" words=40960 exact PASS\n";
    }
    void poison(unsigned a,std::string_view phase){
        d::EnqueueWriteMeshBuffer(dev->mesh_command_queue(),pair.out,sentinel,true);
        read(a,phase,true);
    }
    void enqueue(unsigned a,unsigned i){
        d::EnqueueMeshWorkload(dev->mesh_command_queue(),*(a?pair.reuse:pair.waves).at(i),false);
    }
    void finish(){d::Finish(dev->mesh_command_queue());}
    void validate(unsigned a,std::string_view phase){read(a,phase,false); ++checked;}
    void submit(){
        auto& q=dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q,pair.hidden,fixture.x,true);
        d::EnqueueWriteMeshBuffer(q,pair.down,fixture.down,true);
        auto r=timing::run(*this,[]{return std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now().time_since_epoch()).count();});
        need(checked==424,"missing validations");
        std::ofstream csv("paired-ns.csv"); csv<<"trial,first,waves,reuse\n";
        for(unsigned i=0;i<timing::samples;++i)csv<<i<<','<<timing::names[i%2]<<','<<r.ns[0][i]<<','<<r.ns[1][i]<<'\n';
        csv.close(); need(bool(csv),"trace save failed");
        std::cout<<"poison+oracle checks=424 pre=AB,BA warmups=10 pairs=200\n";
        for(unsigned a:{0,1}){
            auto& v=r.ns[a]; std::sort(v.begin(),v.end());
            std::cout<<timing::names[a]<<" first_ns="<<r.first[a]<<" warmups=10 samples=200 p50_ns="<<v[99]
                     <<" p95_ns="<<v[189]<<" p99_ns="<<v[197]<<'\n';
        }
    }
};
}
int main(int argc,char** argv){
    using namespace expert;
    std::cout<<std::unitbuf;
    try {
        static_assert(std::endian::native==std::endian::little);
        core_dump_guard();
        constexpr std::string_view token="T140-one-node-checked";
        auto ns=std::getenv("DOWN_REUSE_NAMESPACE"),cuda=std::getenv("CUDA_VISIBLE_DEVICES");
        need(ns && token==ns && cuda && !*cuda,"requires namespace");
        const fs::path lab=LAB_ROOT;
        need(argc==7 && std::string_view(argv[1])=="1" && fs::path(argv[2])==lab/".scratch/T121" &&
             fs::path(argv[3])==lab/"probes/down_reuse/kernels" && fs::path(argv[4])==lab/"probes/down_handoff/kernels" &&
             std::string_view(argv[5])=="11x10" && std::string_view(argv[6])=="--physical-authorized" &&
             fs::current_path()==lab/".scratch/T140/authorized-down-reuse/r1","wrong invocation");
        for(int i=2;i<=4;++i)need(fs::canonical(argv[i])==argv[i] && fs::is_directory(argv[i]),"wrong directory");
        verify_plan();
        for(auto p:pins){
            auto path=lab/p.name;
            need(fs::canonical(path)==path,"noncanonical pin");
            if(!p.name.starts_with(".scratch/")) (void)verified(lab,p.name);
        }
        Fixture f;
        f.x=words(verified(lab,".scratch/T121/hidden.bf16",72*512));
        f.down=packed_weights(verified(lab,".scratch/T121/down.bfp8",72*160*1088),72*160);
        auto oracle=words(verified(lab,".scratch/T121/oracle.bf16",160*512));
        auto id=gated_chip(); need(id==0,"unexpected logical id");
        Backend backend{id,f,lab.string(),oracle}; run_session(backend);
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
    catch(...){std::cerr<<"unknown error\n";return 1;}
}
