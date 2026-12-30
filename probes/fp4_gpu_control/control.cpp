// Compile/link only. No call from main and no authorization path.
#include "fixture.hpp"
#include "basalt/kernels/iq_kernels.hpp"
#include "models/deepseek41/ops.hpp"
#include <cuda_runtime_api.h>
#include <chrono>
#include <cstdio>
using namespace fixture;
namespace k=basalt::kernels;
namespace {
void check(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
struct Buffer {
    uint8_t* p=nullptr;
    explicit Buffer(size_t n) { check(cudaMalloc(reinterpret_cast<void**>(&p),n)); }
    Buffer(const Buffer&)=delete;
    ~Buffer() { if(p) cudaFree(p); }
};
struct Timeline {
    cudaStream_t s{};
    cudaEvent_t begin{},end{};
    Timeline() {
        check(cudaStreamCreateWithFlags(&s,cudaStreamNonBlocking));
        check(cudaEventCreate(&begin)); check(cudaEventCreate(&end));
    }
    ~Timeline() { cudaEventDestroy(end); cudaEventDestroy(begin); cudaStreamDestroy(s); }
};
k::NativeExpertLayout layout(int t) {
    require(k::native_expert_supported(t,t,H,F),"unsupported type");
    auto l=k::native_expert_layout(t,t,H,F);
    require(l.gu_row*F==plane(t) && l.up_row==l.gu_row && l.d_row*H==plane(t) &&
            l.up_off==plane(t) && l.down_off==2*plane(t) && l.bytes==bytes(t),"ABI mismatch");
    return l;
}
constexpr int pad=256;
constexpr size_t set_bytes=G*bytes(19)+bytes(39);
constexpr size_t out_bytes=M*G*H*sizeof(float);
struct Bench {
    Timeline clock;
    const k::NativeExpertLayout iq=layout(19),mx=layout(39);
    Buffer weights_gpu{copies*set_bytes}, input{M*H*sizeof(float)}, q{M*H/32*36}, plan{2*512},
           scratch{std::max(k::native_expert_scratch_bytes(iq,G*M),k::native_expert_scratch_bytes(mx,G*M))},
           output{out_bytes+2*pad};
    std::array<Address,copies> ptr{};
    std::array<Rows,5> refs{};
    Bench() {
        auto x=inputs();
        check(cudaMemcpyAsync(input.p,x.data(),M*H*4,cudaMemcpyHostToDevice,clock.s));
        k::quantize_q8_1_rows(reinterpret_cast<float*>(input.p),M,H,q.p,clock.s);
        check(cudaStreamSynchronize(clock.s));
        size_t offset=0;
        for(int id=0;id<=MX;++id) {
            auto b=weights(id);
            int clamps=0;
            refs[id]=oracle(b,id,x,clamps);
            for(int j=0;j<copies;++j) {
                auto dst=weights_gpu.p+j*set_bytes+offset;
                ptr[j][id]=reinterpret_cast<unsigned long long>(dst);
                check(cudaMemcpyAsync(dst,b.data(),b.size(),cudaMemcpyHostToDevice,clock.s));
            }
            check(cudaStreamSynchronize(clock.s));
            offset+=b.size();
        }
        require(offset==set_bytes,"set size");
    }
    void dispatch(Arm a,int m,int slot) {
        int i=0;
        for(const auto& p:plans(a,m,ptr[slot])) if(p.ng) {
            auto dp=plan.p+512*i++;
            basalt::models::deepseek41::put_words(p.w.data(),dp,p.size(),clock.s);
            auto start=reinterpret_cast<int32_t*>(dp)+2*p.ng;
            auto ng=start+p.ng+1;
            auto dst=ng+1;
            k::native_expert_grouped_clamped(p.t==19?iq:mx,limit,reinterpret_cast<unsigned long long*>(dp),
                start,ng,dst,dst+p.ne,p.ng,p.ne,q.p,scratch.p,reinterpret_cast<float*>(output.p+pad),clock.s);
        }
    }
    Rows validate(Arm a,int m,int slot) {
        auto s=clock.s;
        check(cudaMemsetAsync(output.p,0xff,out_bytes+2*pad,s));
        dispatch(a,m,slot);
        check(cudaGetLastError());
        Bytes raw(out_bytes+2*pad);
        check(cudaMemcpyAsync(raw.data(),output.p,raw.size(),cudaMemcpyDeviceToHost,s));
        check(cudaStreamSynchronize(s));
        Rows got(m*groups(a)*H);
        std::memcpy(got.data(),raw.data()+pad,got.size()*4);
        for(size_t i=0;i<raw.size();++i)
            if(i<pad || i>=pad+got.size()*4) require(raw[i]==255,"output guard");
        for(int r=0;r<m;++r) for(int g=0;g<groups(a);++g) {
            auto ref=refs[expert(a,g)].data()+r*H;
            require(relative(&got[(r*groups(a)+g)*H],ref)<.005,"CPU oracle");
        }
        return got;
    }
    void validate_all(int m) {
        std::array<Rows,COUNT> baseline;
        for(int slot=0;slot<copies;++slot) {
            for(Arm a:{ONE_IQ,ONE_MX,ALL_IQ,SPLIT_IQ,MIXED}) {
                auto got=validate(a,m,slot);
                if(!slot) baseline[a]=got;
                else require(got==baseline[a],"rotation changed output");
            }
        }
        require(baseline[ALL_IQ]==baseline[SPLIT_IQ],"split changed IQ");
        for(int r=0;r<m;++r) for(int g=0;g<G;++g) {
            auto pos=(r*G+g)*H;
            auto ref=g==G-1 ? &baseline[ONE_MX][r*H] : &baseline[ALL_IQ][pos];
            require(!std::memcmp(&baseline[MIXED][pos],ref,H*4),"mixed scatter");
            if(g==G-1) require(!std::memcmp(&baseline[ALL_IQ][pos],&baseline[ONE_IQ][r*H],H*4),"single scatter");
        }
    }
    void sample(Arm a,int m,bool rotate,int trial) {
        using timer=std::chrono::steady_clock;
        auto one=[&](int j){ dispatch(a,m,rotate?j:0); };
        for(int j=0;j<copies;++j) one(j);
        check(cudaStreamSynchronize(clock.s));
        auto t=timer::now();
        check(cudaEventRecord(clock.begin,clock.s));
        for(int j=0;j<copies;++j) one(j);
        check(cudaEventRecord(clock.end,clock.s));
        check(cudaGetLastError());
        check(cudaEventSynchronize(clock.end));
        double wall_us=std::chrono::duration<double,std::micro>(timer::now()-t).count();
        float ms=0;
        check(cudaEventElapsedTime(&ms,clock.begin,clock.end));
        require(ms>0 && std::isfinite(ms),"event time");
        std::printf("%d,%d,%d,%d,%.6f,%.6f\n",m,int(rotate),trial,int(a),ms*1000./copies,wall_us/copies);
    }
};
} // namespace

// Retain the entire benchmark in the link check but do not expose any runnable mode.
// Any future authorized integration must establish its own process/device boundary.
void grouped_cost_after_external_admission() {
    Bench b;
    for(int m:{1,2,4,8}) b.validate_all(m);
    std::puts("M,rotating,trial,arm,event_us,wall_us");
    for(int m:{1,2,4,8}) for(int trial=0;trial<20;++trial) for(int mode=0;mode<2;++mode)
        for(int i=0;i<COUNT;++i) b.sample(Arm((trial+i)%COUNT),m,(trial+mode)%2,trial);
    for(int m:{1,2,4,8}) b.validate_all(m);
    std::puts("postcheck PASS");
}
int main() { return 77; }
