// T447. Only expert reads are translated. The logical STQ v8 record boundaries
// are not page-aligned. Split first, then round within the selected physical file.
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
namespace stripe22 {
constexpr uint64_t odd_bit=1ull<<63, base=14680064, end=base+153566576640ull;
struct Record { uint64_t logical, physical; };
#include "layout22.inc"
static_assert(sizeof(records)/sizeof(records[0])==15361 && records[0].logical==base && records[15360].logical==end);
inline bool valid(uint64_t at,uint64_t n) { return at>=base && at<end && n<=end-at; }
struct Span {uint64_t pos, bytes;};
inline Span segment(uint64_t at,uint64_t n) {
    if(!valid(at,n)) return {0,0};
    const auto* r=std::upper_bound(records,records+15361,at,[](uint64_t a,Record b){return a<b.logical;})-1;
    return {r->physical+(at-r->logical),std::min(n,r[1].logical-at)};
}
struct Files {
    int even=-1,odd=-1;
    std::atomic<uint64_t> bytes[2][2]{};
    static int open_direct(const char* name,uint64_t length,uint64_t ino,int64_t change_ns){
        int fd=::open(name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_DIRECT|O_NONBLOCK);
        struct stat st{};
        if(fd<0)return -1;
        if(::fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=getuid()||st.st_nlink!=1||(st.st_mode&0022)||
           uint64_t(st.st_size)!=length||st.st_ino!=ino||st.st_ctim.tv_sec*1000000000LL+st.st_ctim.tv_nsec!=change_ns){
            ::close(fd);return -1;
        }
        return fd;
    }
    Files(){
        const char *p=std::getenv("BASALT_STQ_STRIPE");
        if(!p||std::strcmp(p,stripe))return;
        even=open_direct(source,334067602651ULL,source_ino,source_ctime);
        odd=open_direct(stripe,76723077120ULL,odd_ino,odd_ctime);
        if(even>=0 && odd>=0)std::fprintf(stderr,"STQ22 DIRECT records=7680 alignment=4096\n");
    }
    bool same(int fd)const {
        struct stat a{},b{};
        return even>=0 && odd>=0 && !fstat(even,&a) && !fstat(fd,&b) && a.st_dev==b.st_dev && a.st_ino==b.st_ino;
    }
    ~Files(){if(odd>=0)::close(odd);if(even>=0)::close(even);}
    void report(){
        std::fprintf(stderr,"STQ22 BYTES async=%llu,%llu prompt=%llu,%llu\n",
          (unsigned long long)bytes[0][0].load(),(unsigned long long)bytes[0][1].load(),
          (unsigned long long)bytes[1][0].load(),(unsigned long long)bytes[1][1].load());
    }
};
inline Files& files(){static Files f;return f;}
inline int fd_for(int original,uint64_t r){return (r&odd_bit)?files().odd:original;}
inline uint64_t account(uint64_t r,uint64_t n,unsigned lane){
    files().bytes[lane][r>>63].fetch_add(n,std::memory_order_relaxed);return r;
}
inline bool prompt(int fd,void* dst,uint64_t n,uint64_t at){
    auto& f=files();if(!valid(at,n)||!f.same(fd))return false;
    constexpr uint64_t A=4096;
    auto* out=static_cast<unsigned char*>(dst);
    while(n){
        const auto [r,len]=segment(at,n);
        if(!len)return false;
        const uint64_t pos=r&~odd_bit,skip=pos%A,span=(skip+len+A-1)/A*A;
        void* tmp=nullptr;
        if(skip||span!=len||uintptr_t(out)%A){if(posix_memalign(&tmp,A,span))return false;}
        ssize_t got;
        do{got=::pread(fd_for(f.even,r),tmp?tmp:out,span,off_t(pos-skip));}while(got<0&&errno==EINTR);
        const bool ok=got==ssize_t(span);
        if(tmp&&ok)std::memcpy(out,static_cast<unsigned char*>(tmp)+skip,len);
        std::free(tmp);if(!ok)return false;
        account(r,len,1);n-=len;out+=len;at+=len;
    }
    return true;
}
}
