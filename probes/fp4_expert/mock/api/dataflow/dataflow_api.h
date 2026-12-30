#pragma once
// CPU-only reader harness. Never on the SDK include path.
#include <array>
#include <cstdint>
#include <stdexcept>
namespace sim {
constexpr unsigned page = WEIGHT_BITS==4 ? 576 : 1088;
constexpr std::array<unsigned,6> ct{2,512,2,page,2,WEIGHT_BITS};
std::array<unsigned,5> args;
unsigned k,slot,cb,barriers,pushes;
void need(bool ok) { if(!ok) throw std::runtime_error("reader trace"); }
}
template<unsigned Offset> struct TensorAccessorArgs {
    constexpr unsigned next_compile_time_args_offset() const {return Offset+2;}
};
struct TensorAccessor {
    unsigned id,bytes;
    template<unsigned I> TensorAccessor(TensorAccessorArgs<I>,uint32_t address):id(I/2),bytes(sim::ct[I+1]){
        sim::need(address==sim::args[id]);
    }
};
constexpr unsigned get_compile_time_arg_val(unsigned i){return sim::ct.at(i);}
template<class T> T get_arg_val(unsigned i){return sim::args.at(i);}
void cb_reserve_back(unsigned id,unsigned count){sim::need(id<2 && count==8 && !sim::slot);}
unsigned get_write_ptr(unsigned id){return 16384*(id+1);}
void noc_async_read_page(unsigned p,TensorAccessor a,unsigned dst){
    using namespace sim;
    need(a.id==cb && slot<8);
    const auto stride=cb?page:512;
    need(a.bytes==stride && dst==get_write_ptr(cb)+stride*slot);
    need(p==(cb?(k+slot)*args[4]+args[2]:k+slot));
    if(cb) ++slot;
    cb^=1;
}
void noc_async_read_barrier(){sim::need(sim::slot==8 && !sim::cb); ++sim::barriers;}
void cb_push_back(unsigned id,unsigned count){
    using namespace sim;
    need(count==8 && id==(pushes%2) && barriers==pushes/2+1);
    ++pushes;
    if(id){k+=8;slot=0;}
}
