#pragma once
#include <cstdint>
#include <cstdlib>
#include <cmath>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <pthread.h>

namespace gsq348 {
struct Row { uint32_t pos; int32_t ids[6]; float weights[6], x[5120]; };
static_assert(sizeof(Row)==20532 && __BYTE_ORDER__==__ORDER_LITTLE_ENDIAN__);
// One diagnostic CLI owner. No dynamic lifetime for a possibly outstanding D2H.
inline Row rows[128];
inline int which=-1, count=0, layer=-1;
inline pthread_t owner;
inline bool active(){return which>=0;}
inline void check(bool ok){if(!ok) std::_Exit(118);}
inline void begin(const char* arg,bool valid){
    if(!arg) return;
    check(valid && !active() && arg[0]>='0' && arg[0]<='7' && !arg[1]);
    which=arg[0]-'0'; owner=pthread_self();
}
inline void start(int64_t pos){
    if(!active()) return;
    check(pthread_equal(owner,pthread_self()) && pos==count && count<128 && layer==-1);
    layer=0;
}
template<class Copy> void visit(int il, bool valid, const int32_t* ids, const float* x, Copy copy){
    check(pthread_equal(owner,pthread_self()) && valid && il>=0 && il<40 && il==layer && count<128);
    ++layer;
    if(il) return;
    Row& r=rows[count]; r.pos=count;
    check(ids && x && copy(r.weights));
    std::memcpy(r.x,x,sizeof r.x);
    bool nonzero=false;
    for(float v:r.x){ check(std::isfinite(v)); nonzero |= v!=0; }
    double sum=0;
    for(int k=0;k<6;++k){
        check(ids[k]>=0 && ids[k]<384 && std::isfinite(r.weights[k]) && r.weights[k]>0);
        for(int j=0;j<k;++j) check(ids[j]!=ids[k]);
        r.ids[k]=ids[k]; sum+=r.weights[k];
    }
    check(nonzero && std::abs(sum-1.5)<=1e-5);
}
inline void end(){
    if(!active()) return;
    check(pthread_equal(owner,pthread_self()) && layer==40);
    ++count; layer=-1;
}
inline void finish(){
    if(!active()) return;
    check(pthread_equal(owner,pthread_self()) && layer==-1 && count==128);
    const int dir=open(".",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    struct stat st{};
    check(dir>=0 && !fstat(dir,&st) && st.st_uid==geteuid() && (st.st_mode&07777)==0700);
    uint32_t a=1,b=0;
    auto p=reinterpret_cast<const unsigned char*>(&rows);
    for(size_t i=0;i<sizeof rows;i++){a=(a+p[i])%65521; b=(a+b)%65521;}
    uint32_t h[4]={uint32_t(which),128,sizeof(Row),(b<<16)|a};
    int f=openat(dir,"gsq.bin",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    check(f>=0 && !fstat(f,&st) && st.st_uid==geteuid() && st.st_nlink==1 && S_ISREG(st.st_mode) &&
          (st.st_mode&07777)==0600 && write(f,"GSQ348v1",8)==8 && write(f,h,16)==16 &&
          write(f,p,sizeof rows)==ssize_t(sizeof rows) && write(f,"END348\r\n",8)==8 &&
          fsync(f)==0 && close(f)==0 && close(dir)==0);
}
}
