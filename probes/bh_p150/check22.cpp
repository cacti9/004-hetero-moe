// CPU-only: exercise the actual two patched archives and compare with original direct reads.
#include "stripe22.hpp"
#include "basalt/core/file_reads.hpp"
#include <cassert>
#include <fstream>
#include <string>
#include <vector>
using namespace stripe22;
using Reader=basalt::core::FileReads;
constexpr size_t stride=11288064+512+8192;
static_assert(stride%4096==0);
int main(int argc,char **argv){
    assert(argc==2);
    std::ifstream in(argv[1]);std::string line;std::getline(in,line);
    uint64_t logical=base,odd=0;
    for(int l=0;l<40;++l){
        int layer,g,d,u;uint64_t off,cap;
        assert(in>>layer>>g>>d>>off>>cap>>u);assert(layer==l && off==logical-base && cap==11288064);
        for(int e=0;e<384;++e){
            char tag;int id;uint64_t n;
            assert(in>>tag>>layer>>id>>g>>d>>u>>n);
            assert(tag=='e' && layer==l && id==e && 195<=g && g<=200 && g==u && d==g+1);
            assert(n==92160ull*(72+4*(g-192)+2*(d-192))+44544);
            auto r=records[384*l+e];auto p=e%2 ? odd_bit|odd:logical;
            assert(r.logical==logical && r.physical==p && segment(logical,n).bytes==n);
            for(auto k:{0ull,1ull,4095ull,static_cast<unsigned long long>(n-1)}){
                auto s=segment(logical+k,end-logical-k);assert(s.pos==p+k && s.bytes==n-k);
            }
            if(e%2)odd+=(n+4095)/4096*4096;
            logical+=n;
        }
    }
    assert(logical==end && odd==76723077120ull && !(in>>line));
    assert(!valid(base-1,1) && !valid(end,1) && !valid(base,~0ull));
    const int fd=open(source,O_RDONLY|O_DIRECT|O_NOFOLLOW|O_CLOEXEC);assert(fd>=0);
    Reader reader;std::string err;assert(reader.open(source,fd,err)&&reader.unbuffered());
    assert((fcntl(files().odd,F_GETFL)&O_DIRECT) && (fcntl(files().even,F_GETFL)&O_DIRECT));
    auto* buf=static_cast<uint8_t*>(aligned_alloc(4096,stride*8));
    auto* ref=static_cast<uint8_t*>(aligned_alloc(4096,stride));assert(buf && ref);
    uint64_t checked=0;
    auto batch=[&](int first,bool cross){
        Reader::ReadState states[8];std::vector<Reader::Blob> blobs;
        for(int j=0;j<8;++j){
            int id=first+j;auto lo=records[id].logical;auto bytes=records[id+1].logical-lo;
            if(cross){lo+=bytes-333;bytes=12288;}
            blobs.push_back({lo,bytes,buf+stride*j+(cross?j+1:0),&states[j]});
        }
        reader.start(blobs);
        for(int j=7;j>=0;--j)assert(reader.wait_one(states[j],err));
        assert(reader.wait(err));
        for(auto& b:blobs){
            auto skip=b.off%4096,span=(b.bytes+skip+4095)/4096*4096;assert(span<=stride);
            assert(pread(fd,ref,span,b.off-skip)==ssize_t(span));
            assert(!memcmp(b.dst,ref+skip,b.bytes));
            if(cross || first%384==0){
                memset(b.dst,0,b.bytes);assert(prompt(fd,b.dst,b.bytes,b.off));assert(!memcmp(b.dst,ref+skip,b.bytes));
            }
            if(!cross)checked+=b.bytes;
        }
    };
    for(int l=0;l<40;++l){
        for(int j=0;j<384;j+=8){
            batch(l*384+j,false);
            // Exhaustive parity reads the source twice for evens; keep this
            // synthetic stress below sustained thermal limits, not a timing.
            usleep(45000);
        }
        batch(l*384+128,true);
        std::printf("layer=%d verified=%llu\n",l,(unsigned long long)checked);fflush(stdout);
    }
    assert(checked==end-base && !prompt(fd,buf,1,end) && !prompt(fd,buf,1,base-1));
    Reader::ReadState state; reader.start({{end-1,2,buf,&state}});assert(!reader.wait_one(state,err)&&!reader.wait(err));
    for(auto& lane:files().bytes)for(auto& v:lane)assert(v.load()>0);
    free(buf);free(ref);close(fd);puts("PASS STQ22 15360 records, 1920 mixed batches, 320 cross reads, prompt and bounds");
}
