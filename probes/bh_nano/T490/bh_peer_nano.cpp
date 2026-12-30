// Private Nano bench adapter. No default serial selection, cold fallback or reload.
#include "nano_peer.h"
#include "peer_core.hpp"
#include "nano_device.hpp"
#include "serial9.hpp"
#include "bank_pins.hpp"
#include <openssl/evp.h>
#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <mutex>
#include <spawn.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using namespace nano_peer;
using Device=bh_gsq::BlackholeDevice;
using Binding=p150_serial::Binding;
namespace fs=std::filesystem;
struct File {
    const int fd;
    explicit File(const char* p):fd(::open(p,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK)) { require(fd>=0,"open bank/guard"); }
    File(const File&)=delete;
    ~File(){::close(fd);}
};
struct Hash {
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> p{EVP_MD_CTX_new(), EVP_MD_CTX_free};
    Hash(){ require(p && EVP_DigestInit_ex(p.get(),EVP_sha256(),nullptr)==1,"digest init"); }
    void update(const void* data,size_t n){require(EVP_DigestUpdate(p.get(),data,n)==1,"digest update");}
    void check(const char *pin){
        uint8_t raw[32]; unsigned len=0; char hex[65];
        require(EVP_DigestFinal_ex(p.get(),raw,&len)==1 && len==32,"digest final");
        for(unsigned i=0;i<len;++i) std::snprintf(hex+2*i,3,"%02x",raw[i]);
        require(std::string_view(pin)==hex,"SHA256 mismatch");
    }
};
int lock_fd(const char* key,const char* path){
    const char *value=std::getenv(key); require(value,"need N2 lock descriptors");
    int fd=-1; auto end=value+std::char_traits<char>::length(value);
    auto parsed=std::from_chars(value,end,fd); struct stat a{},b{};
    require(parsed.ec==std::errc{} && parsed.ptr==end && fd>2 && fcntl(fd,F_GETFD)==0 &&
        !fstat(fd,&a) && !lstat(path,&b) && S_ISREG(a.st_mode) && a.st_dev==b.st_dev && a.st_ino==b.st_ino &&
        !flock(fd,LOCK_EX|LOCK_NB),"wrong lock");
    return fd;
}
void preflight(){
    // Locks are inherited from the external N2 supervisor and retained through park.
    require(getuid()!=0 && getenv("BH_VERIFY") && std::string_view(getenv("BH_VERIFY"))=="1","guard settings");
    auto a=std::to_string(lock_fd("NANO_LOCK",NANO_LOCK_PATH));
    auto b=std::to_string(lock_fd("NANO_LEGACY",NANO_LEGACY_PATH));
    require(a!=b,"lock alias");
    File f(NANO_PREFLIGHT); Hash h; std::array<char,4096> buf;
    for(;;){ssize_t n=::read(f.fd,buf.data(),buf.size());require(n>=0,"guard read");if(!n)break;h.update(buf.data(),n);}
    h.check(NANO_GUARD_SHA);
    std::string args[]{"/usr/bin/python3","-IB",NANO_PREFLIGHT,"--locked",a,b};
    char *argv[]{args[0].data(),args[1].data(),args[2].data(),args[3].data(),args[4].data(),args[5].data(),nullptr};
    char lang[]="LANG=C", path[]="PATH=/usr/bin:/bin", home[]="HOME=/home/thebe";
    char *env[]{lang,path,home,nullptr}; pid_t pid;
    require(posix_spawn(&pid,argv[0],nullptr,nullptr,argv,env)==0,"preflight spawn");
    int status=0; pid_t r;
    do { r=waitpid(pid,&status,0); } while(r<0 && errno==EINTR);
    require(r==pid && WIFEXITED(status) && !WEXITSTATUS(status),"active preflight failed");
}
struct Bank {
    File file;
    struct stat st{};
    explicit Bank(const char *path):file(path){
        require(!fstat(file.fd,&st) && S_ISREG(st.st_mode) && st.st_uid==getuid() && st.st_nlink==1 &&
                st.st_size==off_t(Slots*Channels*Stride) && !flock(file.fd,LOCK_SH|LOCK_NB),"bank size/identity");
    }
    void load(Device& dev,const char* pin){
        std::vector<uint8_t> buf(Stride*Channels); Hash hash;
        for(uint64_t slot=0;slot<Slots;++slot){
            for(size_t pos=0;pos<buf.size();){
                ssize_t got=::read(file.fd,buf.data()+pos,buf.size()-pos);
                if(got<0 && errno==EINTR)continue;
                require(got>0,"short bank");pos+=size_t(got);
            }
            hash.update(buf.data(),buf.size());
            for(unsigned ch=0;ch<Channels;++ch)dev.write_dram(ch,Base+slot*Stride,buf.data()+ch*Stride,Stride);
        }
        hash.check(pin);
        struct stat now{};
        require(!fstat(file.fd,&now) && st.st_size==now.st_size && st.st_ctim.tv_sec==now.st_ctim.tv_sec &&
                st.st_ctim.tv_nsec==now.st_ctim.tv_nsec,"bank changed during load");
        dev.check_workers();
        std::fprintf(stderr,"NANO loaded slot=%u experts=7168 sha256=%s\n",dev.device_id(),pin);
    }
};
struct Hardware {
    std::array<std::unique_ptr<Device>,2> cards;
    std::array<Binding,2> bound;
    uint64_t calls[2]{},rows[2]{},widths[Layers][Max+1]{};
    void prepare(){
        require(p150_serial::requested()==std::vector<std::string>{p150_serial::A,p150_serial::B},"require serial A,B");
        Bank a(NANO_A_PATH),b(NANO_B_PATH);
        require(a.st.st_dev!=b.st.st_dev || a.st.st_ino!=b.st.st_ino,"aliased banks");
        for(unsigned c:{0u,1u})bound[c]=p150_serial::resolve(c);
        preflight();
        for(unsigned c:{0u,1u}){
            require(bound[c]==p150_serial::resolve(c),"mapped card changed");
            cards[c]=std::make_unique<Device>(c,true);
            require(bound[c]==p150_serial::resolve(c) && cards[c]->usable_tiles()==120,"identity/grid");
            nano::init(*cards[c]);
            (c?b:a).load(*cards[c],c?NANO_B_SHA:NANO_A_SHA);
        }
    }
    void execute(unsigned c,unsigned l,unsigned n,const uint16_t* x,const int32_t* e,const float* w,float* y){
        nano::run(*cards.at(c),l,n,x,e,w,y); ++calls[c]; rows[c]+=n; ++widths[l][n];
    }
    bool finish(bool clean) noexcept {
        bool ok=clean;
        for(unsigned c:{1u,0u})if(cards[c]){
            if(clean)try{cards[c]->check_workers();}catch(...){ok=false;}
            try{cards[c]->park();}catch(...){ok=false;}
            cards[c].reset();
            try{if(bound[c]!=p150_serial::resolve(c))ok=false;}catch(...){ok=false;}
            std::fprintf(stderr,"NANO closed slot=%u calls=%llu rows=%llu\n",c,(unsigned long long)calls[c],(unsigned long long)rows[c]);
        }
        for(unsigned l=0;l<Layers;++l) {
            std::fprintf(stderr,"NANO ordinal=%u calls_by_width=",l);
            for(unsigned n=1;n<=Max;++n)std::fprintf(stderr,"%s%llu",n==1?"":",",(unsigned long long)widths[l][n]);
            std::fputc('\n',stderr);
        }
        std::fprintf(stderr,"NANO park=%s\n",ok?"clean":"uncertified"); return ok;
    }
};
std::mutex guard;
Hardware hw;
Session<Hardware> session(hw);
template<class F> int apply_locked(F f) noexcept {
    std::lock_guard lock(guard);
    try { f();return 0; }
    catch(const std::exception& e){ std::fprintf(stderr,"NANO fatal: %s\n",e.what()); }
    catch(...){ std::fprintf(stderr,"NANO fatal: unknown exception\n"); }
    session.abort(); return -1;
}
}
extern "C" int nano_start(){return apply_locked([]{session.start();});}
extern "C" int nano_stop(){return apply_locked([]{session.stop();});}
extern "C" int nano_forward(unsigned l,unsigned n,const float* x,const int32_t* e,const float* w,float* y){
    return apply_locked([&]{session.forward(l,n,x,e,w,y);});
}
