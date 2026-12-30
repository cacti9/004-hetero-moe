// Transfer only. Reuse the reviewed T031 physical gates and failure-path lifecycle.
#define main unused_expert_main
#include "../expert_host/host.cpp"
#undef main
#include <chrono>
#include <sys/mman.h>

namespace expert {
constexpr std::array sizes{1u,2u,4u,6u,8u,32u,128u};
constexpr size_t row_bytes=10240, capacity=128*row_bytes;
struct Locked {
    void* p=mmap(nullptr,capacity,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    Locked() {
        need(p!=MAP_FAILED,"mmap failed");
        if(mlock(p,capacity)!=0) {munmap(p,capacity); throw std::runtime_error("mlock failed");}
    }
    Locked(const Locked&)=delete;
    ~Locked(){munmap(p,capacity);}
};
using Clock=std::chrono::steady_clock;
using Times=std::array<int64_t,200>;
void emit(const char* label,const Times& t){
    std::cout<<' '<<label<<'=';
    for(size_t i=0;i<t.size();++i) std::cout<<(i?",":"")<<t[i];
}
template<class Write,class Read>
void measure(unsigned rows,void* src,void* dst,Write write,Read read){
    const size_t n=rows*row_bytes;
    std::vector<uint32_t> pattern(n/4);
    Times writes{},reads{};
    for(unsigned trial=0;trial<210;trial++){
        for(size_t i=0;i<pattern.size();i++) pattern[i]=uint32_t(i)*2654435761u ^ (trial+1)*0x9e3779b9u ^ rows;
        std::memcpy(src,pattern.data(),n);
        auto* poison=static_cast<uint32_t*>(dst);
        for(size_t i=0;i<pattern.size();i++) poison[i]=~pattern[i];
        auto a=Clock::now(); write(n); auto b=Clock::now(); read(n); auto c=Clock::now();
        need(!std::memcmp(dst,pattern.data(),n),"stale or corrupt echo");
        if(trial>=10){
            writes[trial-10]=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
            reads[trial-10]=std::chrono::duration_cast<std::chrono::nanoseconds>(c-b).count();
        }
    }
    std::cout<<"echo rows="<<rows<<" bytes="<<n<<" verified=210";
    emit("write_ns",writes);emit("read_ns",reads);std::cout<<'\n';
}
#ifdef EXPERT_ENABLE_PHYSICAL
struct Echo : MetalBackend {
    Locked src,dst;
    std::array<full_expert::Buffer,sizes.size()> buffers{};
    Echo(ChipId chip,const Fixture& f):MetalBackend{chip,f,{}}{}
    void build(){
        need(dev->compute_with_storage_grid_size()==CoreCoord(11,10),"unexpected grid");
        for(size_t i=0;i<sizes.size();i++) buffers[i]=full_expert::alloc(*dev,row_bytes*sizes[i],2048);
        std::cout<<"echo: 11x10 DRAM page=2048 mlocked=2x1310720\n";
    }
    void submit(){
        auto& q=dev->mesh_command_queue();
        for(size_t i=0;i<sizes.size();i++){
            measure(sizes[i],src.p,dst.p,
                [&](size_t){q.enqueue_write_mesh_buffer(buffers[i],src.p,true);},
                [&](size_t){q.enqueue_read_mesh_buffer(dst.p,buffers[i],true);});
        }
    }
    void release_work() noexcept { for(auto& b:buffers)b.reset(); }
};
#endif
}
int main(int argc,char** argv){
    using namespace expert;
    try{
        std::cout<<std::unitbuf;
        if(argc==2 && std::string_view(argv[1])=="--test"){
            Locked a,b; std::vector<uint32_t> tmp(capacity/4);
            for(unsigned rows:sizes)measure(rows,a.p,b.p,[&](size_t n){std::memcpy(tmp.data(),a.p,n);},[&](size_t n){std::memcpy(b.p,tmp.data(),n);});
            try{measure(1,a.p,b.p,[](size_t){},[](size_t){});}catch(const std::runtime_error&){return 0;}
            return 1;
        }
#ifdef EXPERT_ENABLE_PHYSICAL
        need(argc==2 && std::string_view(argv[1])=="--physical-authorized","missing authorization");
        core_dump_guard(); Fixture empty{}; Echo context(gated_chip(),empty); run_session(context); return 0;
#else
        return 2;
#endif
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
