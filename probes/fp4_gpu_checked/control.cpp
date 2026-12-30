// Offline link target only. No launcher or admission path.
#include "checks.hpp"
#include "basalt/kernels/iq_kernels.hpp"
#include "models/deepseek41/ops.hpp"
#include <cuda_runtime_api.h>
#include <chrono>
using namespace checked;
namespace k=basalt::kernels;
namespace {
using Timer=std::chrono::steady_clock;
void check(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
struct Cuda {
    void* create(Kind k,size_t n) {
        if(k==Stream) { cudaStream_t s{}; check(cudaStreamCreateWithFlags(&s,cudaStreamNonBlocking)); return s; }
        if(k==Event) { cudaEvent_t e{}; check(cudaEventCreate(&e)); return e; }
        void* p=nullptr;
        check(k==Host?cudaMallocHost(&p,n):cudaMalloc(&p,n));
        return p;
    }
    bool drain(void* s) noexcept { return cudaStreamSynchronize(static_cast<cudaStream_t>(s))==cudaSuccess; }
    bool release(Kind k,void* p) noexcept {
        cudaError_t e;
        if(k==Stream) e=cudaStreamDestroy(static_cast<cudaStream_t>(p));
        else if(k==Event) e=cudaEventDestroy(static_cast<cudaEvent_t>(p));
        else e=k==Host?cudaFreeHost(p):cudaFree(p);
        return e==cudaSuccess;
    }
};
k::NativeExpertLayout layout(int t) {
    require(k::native_expert_supported(t,t,H,F),"unsupported type");
    auto l=k::native_expert_layout(t,t,H,F);
    require(l.gu_row*F==plane(t) && l.up_row==l.gu_row && l.d_row*H==plane(t) &&
            l.up_off==plane(t) && l.down_off==2*plane(t) && l.bytes==bytes(t) &&
            k::native_expert_scratch_bytes(l,G*M)==scratch_bytes,"ABI mismatch");
    return l;
}
struct Bench {
    cudaStream_t s;
    cudaEvent_t begin,end;
    uint8_t *host,*gpu,*input,*q,*plan,*scratch,*out;
    const k::NativeExpertLayout iq=layout(19),mx=layout(39);
    std::array<Address,copies> ptr{};
    std::array<Rows,5> refs{};
    Baseline baseline;
    Bytes qref;
    double worst=0;
    explicit Bench(Scope<Cuda>& h) {
        s=static_cast<cudaStream_t>(h.get(Stream));
        begin=static_cast<cudaEvent_t>(h.get(Event));
        end=static_cast<cudaEvent_t>(h.get(Event));
        auto alloc=[&](size_t n){return static_cast<uint8_t*>(h.get(Device,n));};
        static_assert(copies*slice<=bytes(39) && scratch_bytes+2*pad<=bytes(39));
        host=static_cast<uint8_t*>(h.get(Host,bytes(39)));
        gpu=alloc(copies*set_bytes); input=alloc(M*H*4);
        q=alloc(q_bytes+2*pad)+pad;
        plan=alloc(2*plan_step)+pad;
        scratch=alloc(scratch_bytes+2*pad)+pad;
        out=alloc(copies*slice);
        auto x=inputs();
        std::memcpy(host,x.data(),M*H*4);
        check(cudaMemcpyAsync(input,host,M*H*4,cudaMemcpyHostToDevice,s));
        poison(q-pad,q_bytes+2*pad);
        k::quantize_q8_1_rows(reinterpret_cast<float*>(input),M,H,q,s);
        check(cudaGetLastError());
        read(q-pad,q_bytes+2*pad);
        sentinel(host,pad); sentinel(host+pad+q_bytes,pad);
        qref.assign(host,host+q_bytes+2*pad);
        for(int id=0;id<=MX;++id) {
            int clamps=0;
            refs[id]=oracle(weights(id),id,x,clamps);
        }
        upload(false);
    }
    void read(const uint8_t* p,size_t n) {
        require(n<=bytes(39),"host capacity");
        check(cudaMemcpyAsync(host,p,n,cudaMemcpyDeviceToHost,s));
        check(cudaStreamSynchronize(s));
    }
    void upload(bool shifted) {
        size_t offset=0;
        for(int id=0;id<=MX;++id) {
            auto b=weights(id);
            auto first=b.begin()+2*plane(type(id));
            for(int j=0;j<copies;++j) {
                if(shifted && j) std::rotate(first,first+plane(type(id))/H,b.end());
                auto dst=gpu+j*set_bytes+offset;
                ptr[j][id]=reinterpret_cast<unsigned long long>(dst);
                std::memcpy(host,b.data(),b.size());
                check(cudaMemcpyAsync(dst,host,b.size(),cudaMemcpyHostToDevice,s));
                check(cudaStreamSynchronize(s));
            }
            offset+=b.size();
        }
        require(offset==set_bytes,"set size");
    }
    void poison(uint8_t* p,size_t n) { check(cudaMemsetAsync(p,255,n,s)); }
    void reset(int slots) {
        poison(out,slots*slice); poison(scratch-pad,scratch_bytes+2*pad); poison(plan-pad,2*plan_step);
    }
    void guards() {
        read(q-pad,q_bytes+2*pad);
        require(!std::memcmp(host,qref.data(),qref.size()),"Q8 mutation");
        read(plan-pad,2*plan_step);
        for(int j=0;j<2;++j) {
            auto p=host+j*plan_step;
            sentinel(p,pad); sentinel(p+pad+312,512-312+pad);
        }
        read(scratch-pad,scratch_bytes+2*pad);
        sentinel(host,pad); sentinel(host+pad+scratch_bytes,pad);
    }
    void dispatch(Arm a,int m,int slot,int dest=0) {
        int i=0;
        for(const auto& p:plans(a,m,ptr[slot])) if(p.ng) {
            auto dp=plan+plan_step*i++;
            basalt::models::deepseek41::put_words(p.w.data(),dp,p.size(),s);
            check(cudaGetLastError()); // before grouped probes can consume launch errors
            auto start=reinterpret_cast<int32_t*>(dp)+2*p.ng;
            auto ng=start+p.ng+1;
            auto dst=ng+1;
            k::native_expert_grouped_clamped(p.t==19?iq:mx,limit,reinterpret_cast<unsigned long long*>(dp),
                start,ng,dst,dst+p.ne,p.ng,p.ne,q,scratch,reinterpret_cast<float*>(out+dest*slice+pad),s);
            check(cudaGetLastError());
        }
    }
    void validate(bool establish) {
        for(int m:{1,2,4,8}) {
            for(int slot=0;slot<copies;++slot) for(Arm a:{ONE_IQ,ONE_MX,ALL_IQ,SPLIT_IQ,MIXED}) {
                reset(1);
                dispatch(a,m,slot);
                read(out,slice);
                auto got=output(host,m,a);
                for(int r=0;r<m;++r) for(int g=0;g<groups(a);++g) {
                    auto ref=refs[expert(a,g)].data()+r*H;
                    auto error=relative(&got[(r*groups(a)+g)*H],ref);
                    require(error<.005,"CPU oracle"); worst=std::max(worst,error);
                }
                baseline.compare(got,m,a,0,establish && !slot);
                guards();
            }
            auto& b=baseline.first[m];
            require(!std::memcmp(b[ALL_IQ].data(),b[SPLIT_IQ].data(),m*G*H*4),"IQ split");
            for(int r=0;r<m;++r) for(int g=0;g<G;++g) {
                auto pos=(r*G+g)*H;
                auto ref=g==G-1 ? &b[ONE_MX][r*H] : &b[ALL_IQ][pos];
                require(!std::memcmp(&b[MIXED][pos],ref,H*4),"mixed scatter");
                if(g==G-1) require(!std::memcmp(&b[ALL_IQ][pos],&b[ONE_IQ][r*H],H*4),"single scatter");
            }
        }
    }
    void stress() {
        upload(true);
        for(int m:{1,2,4,8}) for(int phase=0;phase<=COUNT;++phase) {
            auto arm=[&](int j){return Arm(phase==COUNT?j%COUNT:phase);};
            reset(copies);
            for(int j=0;j<copies;++j) dispatch(arm(j),m,j,j);
            read(out,copies*slice); // first sync after all 24 submissions
            for(int j=0;j<copies;++j) baseline.compare(output(host+j*slice,m,arm(j)),m,arm(j),j);
            guards();
        }
        upload(false);
    }
    Sample sample(Key key,Timer::time_point epoch) {
        auto a=Arm(key.arm);
        auto one=[&](int j){dispatch(a,key.m,key.rotate?j:0);};
        reset(1);
        for(int j=0;j<copies;++j) one(j);
        poison(out,slice);
        check(cudaStreamSynchronize(s));
        auto t=Timer::now();
        check(cudaEventRecord(begin,s));
        for(int j=0;j<copies;++j) one(j);
        check(cudaEventRecord(end,s));
        check(cudaEventSynchronize(end));
        double wall=std::chrono::duration<double,std::micro>(Timer::now()-t).count();
        float ms=0;
        check(cudaEventElapsedTime(&ms,begin,end));
        read(out,slice);
        baseline.compare(output(host,key.m,a),key.m,a);
        guards();
        return {key,ms*1000./copies,wall/copies,std::chrono::duration<double,std::micro>(t-epoch).count()};
    }
};
} // namespace

// Standalone link witness only. A later reviewed wrapper would have to provide
// a private, externally quarantined output FILE*, and verify exit + receipt.
bool grouped_checked_after_external_admission(FILE* sink) {
    Cuda api;
    std::string result;
    if(!sink) return false;
    bool consumed=false;
    bool ok=transaction(api,[&](Scope<Cuda>& h){
        require(!k::iq_old_kernels() && !k::native_grouped_v1() && k::native_grouped_gu2()==2 &&
                k::native_expert_phase()==0 && k::native_grouped_set_dependents(true),"dispatch defaults");
        Bench b(h);
        b.validate(true);
        b.stress();
        Results samples;
        auto epoch=Timer::now();
        for(int i=0;i<800;++i) samples.rows.push_back(b.sample(key(i),epoch));
        b.validate(false);
        result=samples.csv()+"# worst_relative="+std::to_string(b.worst)+"\n";
    },[&]{ consumed=true; return flush_close(sink,result); });
    if(!consumed && std::fclose(sink)!=0) return false;
    return ok;
}
int main() { return 77; }
