// CPU-only fake BAR and NoC transport; compile the actual pattern loop against both.
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <array>
#include <cassert>
constexpr unsigned BH_DRAM_CHANNELS=8;
constexpr unsigned kDramX[8]={0,1,2,3,4,5,6,7}, kDramY[8]={};
constexpr uint64_t kBar4WindowBytes=64;
constexpr int TENSTORRENT_IOCTL_NOC_READ=0;
struct tenstorrent_noc_read { unsigned argsz,x,y,width; uint64_t addr,value; };
std::string hex32(uint32_t x){return std::to_string(x);}
void fence_before_mmio_read() {}
void fence_after_mmio_read() {}
struct Fake {
    int fd=0;
    alignas(64) std::array<uint32_t,128> lines{};
    struct View {
        uint8_t* ptr;
        struct Channel {
            uint8_t* line;
            uint8_t* operator+(uint64_t base) const { assert(base==(320ull<<20)); return line; }
        };
        Channel operator+(uint64_t delta) const { assert(delta<512);return {ptr+delta}; }
    } map4{reinterpret_cast<uint8_t*>(lines.data())};
    unsigned reads=0,writes=0;
    int fault=0;
    unsigned bar0_rd32(unsigned){return 0;}
};
static Fake *bus;
int ioctl(int,int,tenstorrent_noc_read* r) {
    auto addr=r->addr-(320ull<<20);
    assert(r->x<8 && r->width==4 && addr<64 && addr%4==0);
    unsigned i=r->x*16+addr/4;
    assert(i==bus->reads%128 && bus->writes==(bus->reads/128+1)*8);
    bus->reads++;
    r->value=bus->lines[i];
    if(i==123 && bus->reads>128) {
        if(bus->fault==1) r->value^=1;
        if(bus->fault==2) bus->lines[i]^=1;
        if(bus->fault==3) return -1;
    }
    return 0;
}
struct BlackholeDevice {
    Fake *impl_;
    void write_dram(unsigned c,uint64_t offset,const void* src,unsigned bytes){
        assert(c==impl_->writes%8 && bytes==64 && offset==(320ull<<20));
        ++impl_->writes;
        if(impl_->fault==4 && c==7)c=6;
        std::memcpy(impl_->lines.data()+16*c,src,bytes);
    }
    void test_bar4();
};
#include "bar21.inc"
int main(){
    for(int fault=0;fault<=4;fault++) {
        Fake f; bus=&f; f.fault=fault;
        try {BlackholeDevice{&f}.test_bar4();}
        catch(const std::runtime_error&){assert(fault);continue;}
        assert(!fault && f.writes==16 && f.reads==256);
    }
}
