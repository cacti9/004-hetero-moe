// CPU-only official MXFP4 -> T373 full-width gate, up, down strips.
#include "bh_gsq_quant.h"
#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <omp.h>
#include <random>
#include <stdexcept>
#include <sys/stat.h>
#include <unistd.h>

namespace {
using namespace bh_gsq;
constexpr int K=5120, F=2304, N=K*F;
constexpr size_t SRC=N/2+N/32, DST=F/16*bh_strip_bytes(BH_FMT_BFP4,K);
static_assert(3*SRC==18800640 && 3*DST==19906560 && DST==K/16*bh_strip_bytes(BH_FMT_BFP4,F));
constexpr float fp4[]={0,.5,1,1.5,2,3,4,6,-0.f,-.5,-1,-1.5,-2,-3,-4,-6};

void pack(const uint8_t* src, uint8_t* dst, int k) {
    const size_t stride=bh_strip_bytes(BH_FMT_BFP4,k);
    int bad=0;
    #pragma omp parallel for schedule(dynamic) reduction(|:bad)
    for(int s=0;s<N/(16*k);++s) {
        try {
            thread_local float w[16*K];
            const auto* codes=src+s*8*k;
            const auto* scales=src+N/2+s*k/2;
            for(int b=0;b<k/2;++b) {
                float scale=std::ldexp(1.f,int(scales[b])-127);
                if(scales[b]==255 || !std::isfinite(6.f*scale)) {
                    bad=1;
                    break;
                }
                for(int j=0;j<16;++j) {
                    unsigned v=codes[16*b+j];
                    w[32*b+2*j]=fp4[v&15]*scale;
                    w[32*b+2*j+1]=fp4[v>>4]*scale;
                }
            }
            if(bad) continue;
            auto bytes=pack_strip_bfp4(w,k,true);
            if(bytes.size()!=stride) bad=1;
            else std::memcpy(dst+s*stride,bytes.data(),stride);
        } catch(...) { bad=1; }
    }
    if(bad) throw std::runtime_error("invalid scale or strip packing failure");
}

// Independent flat source decode; match matvec_strip_proxy's alternating tile sums.
void project(const uint8_t* src, const uint8_t* dst, int k, const uint16_t* x, float* y) {
    for(int r=0;r<N/k;r+=16) {
        if(dst) {
            matvec_strip_proxy(dst+r/16*bh_strip_bytes(BH_FMT_BFP4,k),BH_FMT_BFP4,k,x,y+r,nullptr,true);
            continue;
        }
        for(int i=r;i<r+16;++i) {
            float sum[2]={};
            for(int j=0;j<k;++j) {
                int p=i*k+j;
                int code=(src[p/2]>>(4*(p%2)))&15;
                float w=std::ldexp(fp4[code],int(src[N/2+p/32])-127);
                sum[j/16%2]+=w*bf16_to_f32(x[j]);
            }
            y[i]=sum[0]+sum[1];
        }
    }
}

void expert(const uint8_t* src, const uint8_t* dst, const uint16_t* x, float* y) {
    float g[F],u[F];
    uint16_t h[F];
    project(src,dst,K,x,g);
    project(src+SRC,dst ? dst+DST : nullptr,K,x,u);
    for(int i=0;i<F;++i) {
        float a=std::min(g[i],10.f), b=std::clamp(u[i],-10.f,10.f);
        h[i]=f32_to_bf16(a/(1.f+std::exp(-a))*b);
    }
    project(src+2*SRC,dst ? dst+2*DST : nullptr,F,h,y);
}

void check(size_t index, const uint8_t* src, const uint8_t* dst) {
    uint16_t x[K];
    std::mt19937 rng(385);
    for(auto& v:x) v=f32_to_bf16(float(rng()>>8)*0x1p-23f-1.f);
    float ref[K],got[K];
    expert(src,nullptr,x,ref);
    expert(src,dst,x,got);
    double aa=0,bb=0,ab=0,err=0,peak=0;
    for(int i=0;i<K;++i) {
        double a=ref[i], b=got[i];
        aa+=a*a; bb+=b*b; ab+=a*b; err+=(a-b)*(a-b);
        peak=std::max(peak,std::abs(a-b));
    }
    double rel=std::sqrt(err/aa), cos=ab/std::sqrt(aa*bb);
    bool sane=aa>0 && bb>0 && std::isfinite(rel) && rel<0.75 && cos>0.75;
    std::printf("proxy index=%zu seed=385 ref_norm=%g out_norm=%g rel_l2=%g cosine=%g rmse=%g max_abs=%g sane=%d\n",
                index,std::sqrt(aa),std::sqrt(bb),rel,cos,std::sqrt(err/K),peak,sane);
    std::fflush(stdout);
    if(!sane) throw std::runtime_error("expert proxy sanity failure");
}

void transfer(int fd, std::vector<uint8_t>& buf, bool writing) {
    size_t pos=0;
    while(pos<buf.size()) {
        auto p=buf.data()+pos;
        size_t left=buf.size()-pos;
        ssize_t n=writing ? write(fd,p,left) : read(fd,p,left);
        if(n<0 && errno==EINTR) continue;
        if(n<=0) throw std::runtime_error(n ? std::strerror(errno) : "short I/O");
        pos+=n;
    }
}
}

int main(int argc,char** argv) try {
    if(argc!=3) throw std::runtime_error("usage: hot_pack INPUT OUTPUT");
    omp_set_num_threads(std::min(12,omp_get_max_threads()));
    int in=open(argv[1],O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if(in<0) throw std::runtime_error(std::strerror(errno));
    struct stat st{};
    if(fstat(in,&st) || !S_ISREG(st.st_mode) || st.st_size<=0 || st.st_size%(3*SRC))
        throw std::runtime_error("expected nonempty regular file of 18800640-byte records");
    size_t count=st.st_size/(3*SRC);
    std::vector<uint8_t> src(3*SRC),dst(3*DST);
    int out=open(argv[2],O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    if(out<0) throw std::runtime_error(std::strerror(errno));
    try {
        if(fchmod(out,0600)) throw std::runtime_error(std::strerror(errno));
        for(size_t i=0;i<count;++i) {
            transfer(in,src,false);
            for(int m=0;m<3;++m) pack(src.data()+m*SRC,dst.data()+m*DST,m==2 ? F : K);
            if(i==0 || i==713 || i==750 || i==1463) check(i,src.data(),dst.data());
            transfer(out,dst,true);
        }
        if(fsync(out) || close(out)) throw std::runtime_error(std::strerror(errno));
    } catch(...) { unlink(argv[2]); throw; }
    close(in);
    std::printf("records=%zu bytes=%zu\n",count,count*3*DST);
} catch(const std::exception& e) {
    std::fprintf(stderr,"hot_pack: %s\n",e.what());
    return 1;
}
