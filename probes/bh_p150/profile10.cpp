// T404: MMIO only on serial A, only within its normal resident pool, no DMA.
#include <quarter.hpp>
#include "brisc_bh_gsq.inc"
#include <array>
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>
extern int profile_kind;
extern thread_local uint8_t* capture10;
using namespace bh_gsq;
using namespace p150;
using Clock=std::chrono::steady_clock;
static double elapsed(Clock::time_point a) {return std::chrono::duration<double>(Clock::now()-a).count();}
static void check(bool b){if(!b) throw std::runtime_error("profile guard");}
static void credit(int i){printf("CREDIT %d\n",i);fflush(stdout);check(getchar()=='+');}
int main(int argc,char** argv) try {
    constexpr size_t n=32, stride=622080, GU=13271040, DN=6635520, bytes=n*(GU+DN), part=bytes/8;
    constexpr uint64_t base=320ull<<20;
    static_assert(bytes==n*stride*4*8);
    check(argc==2); int fd=open(argv[1],O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    check(fd>=0 && lseek(fd,0,SEEK_END)==1500ll*(GU+DN) && lseek(fd,0,SEEK_SET)==0);
    std::vector<uint8_t> gu(GU),dn(DN),buf(bytes);
    credit(0); BlackholeDevice d(0,false);
    d.load_firmware(brisc_bh_gsq_bin,sizeof(brisc_bh_gsq_bin));d.check_workers();
    auto p=d.init_expert_pool(0,1,576,5120,BH_FMT_BFP4,base,BH_DRAM_CHANNEL_BYTES);
    check(d.usable_tiles()==120 && p.ksplit_gu && p.slot_stride==stride && p.pool_base==base && p.max_slots>=4*n);
    credit(1); double io=0,both=0,host=0;
    posix_fadvise(fd,0,bytes,POSIX_FADV_DONTNEED);
    for(size_t r=0;r<n;r++) {
        auto t=Clock::now();
        if(r+1<n) posix_fadvise(fd,(r+1)*(GU+DN),GU+DN,POSIX_FADV_WILLNEED);
        check(read(fd,gu.data(),GU)==GU && read(fd,dn.data(),DN)==DN);io+=elapsed(t);
        t=Clock::now();write_quarters(d,p,r,gu,dn);both+=elapsed(t);
    }
    auto physical=write_seconds;write_seconds=0;
    check(lseek(fd,0,SEEK_SET)==0);
    for(size_t r=0;r<n;r++) {
        check(read(fd,gu.data(),GU)==GU && read(fd,dn.data(),DN)==DN);
        capture10=buf.data();auto t=Clock::now();write_quarters(d,p,r,gu,dn);host+=elapsed(t);capture10=nullptr;
    }
    close(fd);
    fprintf(stderr,"PROFILE bytes=%zu read=%.6f quarter=%.6f slot=%.6f host_slot=%.6f host_all=%.6f legacy_GBs=%.4f\n",bytes,io,both-physical,physical,write_seconds,host,1e-9*bytes/physical);
    int step=2;
    for(int kind:{0,1,2,3,3,2,1,0}) {
        credit(step++);auto t=Clock::now();profile_kind=kind;
        for(unsigned ch=0;ch<8;ch++) {
            if(kind>0) d.write_dram(ch,base,buf.data()+part*ch,part);
            else {
                constexpr size_t chunk=27648;
                for(size_t i=0;i<part;i+=chunk){size_t len=std::min(chunk,part-i);profile_kind=i+len==part?-1:0;d.write_dram(ch,base+i,buf.data()+part*ch+i,len);}
            }
        }
        fprintf(stderr,"BAR kind=%d GBs=%.4f\n",kind,1e-9*bytes/elapsed(t));
    }
    d.check_workers();d.park();fprintf(stderr,"PROFILE parked\n");
} catch(const std::exception& e){fprintf(stderr,"STOP %s\n",e.what());return 1;}
