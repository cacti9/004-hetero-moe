// CPU-only. Link to the exact patched archives, no CUDA runtime.
#include "stripe16.hpp"
#include "basalt/core/file_reads.hpp"
#include <cassert>
#include <memory>
#include <string>
#include <vector>
int main(){
    using namespace stripe16;
    using Reader=basalt::core::FileReads;
    const int fd=open(source,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);assert(fd>=0);
    Reader reader;std::string err;assert(reader.open(source,fd,err)&&reader.unbuffered());
    const auto n=record+4096;auto* buf=static_cast<uint8_t*>(aligned_alloc(4096,n*4));assert(buf);
    auto ref=std::make_unique<uint8_t[]>(n);
    for(unsigned l=0;l<40;++l){
        const uint64_t a=base+l*384*record;
        Reader::ReadState states[4];
        std::vector<Reader::Blob> b={{a,record,buf,&states[0]}, {a+383*record,record,buf+n,&states[1]},
            {a+record-333,12288,buf+2*n+13,&states[2]}, {a+2*record-8193,21000,buf+3*n+1,&states[3]}};
        reader.start(b);
        for(int j=3;j>=0;--j)assert(reader.wait_one(states[j],err));
        assert(reader.wait(err));
        for(auto& x:b){
            assert(pread(fd,ref.get(),x.bytes,x.off)==ssize_t(x.bytes));assert(!memcmp(ref.get(),x.dst,x.bytes));
            memset(x.dst,0,x.bytes);assert(prompt(fd,x.dst,x.bytes,x.off));assert(!memcmp(ref.get(),x.dst,x.bytes));
        }
    }
    assert(!prompt(fd,buf,1,end)&&!prompt(fd,buf,1,base-1));
    for(auto& lane:files().bytes)for(auto& v:lane)assert(v.load()>=40*record);
    free(buf);close(fd);puts("PASS T426 async + prompt, 40 layers");
}
