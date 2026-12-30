#include "backend.hpp"
#include "factory.hpp"
namespace expert {
struct Backend : MetalBackend {
    Words b_data, input, poison, b_check;
    Backend(ChipId chip,const fs::path& path): MetalBackend{chip,path.string()} {}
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
        std::cout << "live grid verified: 11x10 (110 distinct TENSIX workers; 72 active)\n";
        work=full_expert::build_pair(*dev,kernels);
        need(work.stages.size()==2,"missing control");
        b_data=weights();
        b_check.assign(b_data.size(),poison_word);
        poison.assign(n_tiles*words_per_m8,poison_word);
        raw=poison;
    }
    void submit(){
        auto& q=dev->mesh_command_queue();
        d::EnqueueWriteMeshBuffer(q,work.b,b_data,true);
        auto check_b=[&]{
            std::fill(b_check.begin(),b_check.end(),poison_word);
            d::EnqueueReadMeshBuffer(q,b_check,work.b,true);
            need(b_check==b_data,"B readback mismatch");
            std::cout<<"B identical bytes=6635520\n";
        };
        check_b();
        auto run=[&](Panel panel,unsigned nk,bool blank){
            const auto name=blank?std::string("zero.bf16"):
                std::string(nk?"nk-":"kn-")+std::to_string(panel.t)+"-"+std::to_string(panel.j)+".bf16";
            need(!fs::exists(name) && !fs::is_symlink(name),"existing output");
            std::cout<<"begin "<<name<<'\n';
            raw=poison;
            d::EnqueueWriteMeshBuffer(q,work.out,poison,true);
            d::EnqueueMeshWorkload(q,*work.stages.at(nk),false);
            d::EnqueueReadMeshBuffer(q,raw,work.out,true);
            need(raw.size()==poison.size(),"short read");
            std::ofstream f(name,std::ios::binary);
            f.write(reinterpret_cast<const char*>(raw.data()),raw.size()*4);
            f.close(); need(bool(f),"save failed");
            check(raw,b_data,panel,nk,blank);
        };
        for(auto panel:panels){
            input=impulse(panel,false);
            d::EnqueueWriteMeshBuffer(q,work.x,input,true);
            run(panel,0,false);
            run(panel,1,false);
        }
        // Paired release does not clear DST. End successful runs with a
        // zero-input projection through the same math-clear protocol.
        input=impulse({},true);
        d::EnqueueWriteMeshBuffer(q,work.x,input,true);
        run({},0,true);
        check_b();
    }
};

// Keep the whole worker link-checked even while main unconditionally vetoes admission.
[[gnu::used]] void worker(const fs::path& kernels){
    verify_plan();
    auto id=gated_chip(); need(id==0,"unexpected logical id");
    Backend backend{id,kernels};
    run_session(backend);
    std::cout<<"T188 worker complete\n";
}
}

int main(int argc,char** argv){
    using namespace expert;
    std::cout<<std::unitbuf;
    try{
        core_dump_guard();
        need(argc==4 && std::string_view(argv[2])=="11x10" && std::string_view(argv[3])=="--physical-authorized","wrong invocation");
        auto token=std::getenv("FP4_TRANSPOSE_NAMESPACE"),cuda=std::getenv("CUDA_VISIBLE_DEVICES");
        need(token && std::string_view(token)=="T188-one-node-checked" && cuda && !*cuda,"requires namespace wrapper");
        const fs::path kernels=argv[1];
        need(kernels==fs::canonical(kernels) && fs::is_directory(kernels),"kernel directory");
        for(auto& p:pins){
            need(!fs::is_symlink(kernels/p.name),"linked kernel");
            (void)verified(kernels,p.name);
        }
        need(false,"T188 link only; separate supervised review required");
        worker(kernels);
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
    catch(...){std::cerr<<"unknown error\n";return 1;}
}
