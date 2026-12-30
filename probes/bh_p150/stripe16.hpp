// T426, opt-in only in the pinned native dual ELF. Never translate trunk or loader ranges.
#pragma once
#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
namespace stripe16 {
constexpr uint64_t base=14680064, record=18800640, end=base+15360*record;
// Private offset space: bit 63 cannot be set in any valid Linux off_t. Strip it
// only at the POSIX submission boundary, preserving async tags and retry offsets.
constexpr uint64_t odd_bit=uint64_t(1)<<63;
constexpr const char *source="/home/thebe/p150-mxfp4/DeepSeek-V4.1-Flash-1214-01.basalt";
constexpr const char *stripe="/home/thebe/ResourceVol/p150-serving/v1/mxfp4-stripe/odd-experts.bin";
inline uint64_t boundary(uint64_t at){return at+record-(at-base)%record;}
inline uint64_t route(uint64_t at){
    const auto id=(at-base)/record;
    return id%2 ? odd_bit | ((id/2)*record+(at-base)%record) : at;
}
inline bool valid(uint64_t pos,uint64_t size){return pos>=base && pos<end && size<=end-pos;}
struct Files {
    int even=-1,odd=-1;
    std::atomic<uint64_t> bytes[2][2]{};
    static int open_direct(const char* path,off_t expected){
        const int fd=::open(path,O_DIRECT|O_NOFOLLOW|O_RDONLY|O_CLOEXEC|O_NONBLOCK);
        struct stat st{};
        if(fd<0)return -1;
        if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size!=expected||st.st_uid!=getuid()||st.st_nlink!=1||(st.st_mode&0022)){
            ::close(fd);return -1;
        }
        return fd;
    }
    Files(){
        auto* p=std::getenv("BASALT_MX_STRIPE");
        if(!p||std::strcmp(p,stripe))return;
        even=open_direct(source,288792511757LL);odd=open_direct(p,7680*record);
        if(even>=0 && odd>=0)std::fprintf(stderr,"MX16 DIRECT stride=18800640 records=7680\n");
    }
    bool same(int fd)const{
        struct stat a{},b{};return even>=0 && odd>=0 && !fstat(even,&a) && !fstat(fd,&b) && a.st_dev==b.st_dev && a.st_ino==b.st_ino;
    }
    ~Files(){
        if(odd>=0)::close(odd);
        if(even>=0)::close(even);
    }
    void report(){
        std::fprintf(stderr,"MX16 BYTES async=%llu,%llu prompt=%llu,%llu\n",
            (unsigned long long)bytes[0][0].load(),(unsigned long long)bytes[0][1].load(),
            (unsigned long long)bytes[1][0].load(),(unsigned long long)bytes[1][1].load());
    }
};
inline Files& files(){static Files f;return f;}
inline int fd_for(int original,uint64_t offset){return (offset&odd_bit)?files().odd:original;}
inline uint64_t account(uint64_t at,uint64_t n,unsigned lane){
    const uint64_t r=route(at);
    files().bytes[lane][r>>63].fetch_add(n,std::memory_order_relaxed);return r;
}
// Prefill and ahead already call us on parallel worker threads. Use O_DIRECT
// even on unaligned pinned destinations by staging the unaligned range.
inline bool prompt(int fd,void* dst,uint64_t n,uint64_t at){
    auto& f=files();if(!valid(at,n)||!f.same(fd))return false;
    constexpr uint64_t A=4096;
    auto* out=static_cast<unsigned char*>(dst);
    while(n){
        const uint64_t len=std::min(n,boundary(at)-at),r=account(at,len,1);
        const uint64_t pos=r&~odd_bit,skip=pos%A,span=(skip+len+A-1)/A*A;
        void* tmp=nullptr;
        if(skip || span!=len || uintptr_t(out)%A){if(posix_memalign(&tmp,A,span))return false;}
        ssize_t got;
        do{got=::pread(fd_for(f.even,r),tmp?tmp:out,span,off_t(pos-skip));}while(got<0 && errno==EINTR);
        const bool ok=got==ssize_t(span);
        if(tmp && ok)std::memcpy(out,static_cast<unsigned char*>(tmp)+skip,len);
        std::free(tmp);if(!ok)return false;
        n-=len;out+=len;at+=len;
    }
    return true;
}
}
