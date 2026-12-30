#include "images.hpp"
#include <iostream>
using namespace binding;
struct Memory {
    enum class Loading { CONTIGUOUS_XIP, DISCRETE } mode=Loading::CONTIGUOUS_XIP;
    Words payload{0x03020100,0x07060504};
    uint32_t text=4,packed=8,address=0,base=0,count=2,offset=0,n=1,calls=1;
    auto get_loading() const {return mode;}
    auto get_text_addr() const {return base;}
    auto get_packed_size() const {return packed;}
    auto get_text_size() const {return text;}
    auto num_spans() const {return n;}
    const auto& data() const {return payload;}
    void process_spans(auto callback) const {
        for(unsigned i=0;i<calls;i++) callback(payload.cbegin()+offset,address,count);
    }
};
struct Kernel {
    std::string name;
    Words proc;
    std::vector<const Memory*> bins;
    const auto& binaries(U key) const {require(key==999,"wrong build key");return bins;}
    auto expected_num_binaries() const {return proc.size();}
    auto get_kernel_processor_type(unsigned i) const {return proc.at(i);}
    auto get_full_kernel_name() const {return name;}
};
struct Case {
    Memory mem[5];
    Kernel k[3]={{"reader/17/",{1},{mem}},{"writer/43/",{0},{mem+1}},
                 {"compute/65/",{0,1,2},{mem+2,mem+3,mem+4}}};
    Words handles{55,42,103};
    U key=999;
    Records rec{};
    Case(){
        for(unsigned i=0;i<3;i++) {
            rec[i].ptr=reinterpret_cast<uintptr_t>(&k[i]); rec[i].handle=handles[i];
            rec[i].full_name=k[i].name; rec[i].text=Words(k[i].bins.size(),4);
        }
        for(unsigned i=1;i<5;i++) mem[i].payload[1]+=i;
    }
    Images read() const {
        return capture(rec,key,handles,[&](U h)->const Kernel*{
            return h==55?k:h==42?k+1:h==103?k+2:nullptr;
        });
    }
};
int main(){
    Case c;
    auto e=c.read(); unchanged(e,c.read());
    require(e[0].packed=="8a851ff82ee7048ad09ec3847f1ddf44944104d2cbd17ef4e3db22c6785a0d45","SHA-256 vector");
    const std::string cpus[]={"ncrisc","brisc","trisc0","trisc1","trisc2"};
    for(unsigned i=0;i<5;i++) {
        require(e[i].cpu==cpus[i] && e[i].key==999 && e[i].handle==c.handles[i<2?i:2] &&
                e[i].packed==digest(c.mem[i].payload) && e[i].spans==std::vector<Span>{{0,0,2}},"projection");
    }
    int count=0;
    auto reject=[&](auto mutation,bool drift=false){
        Case test; auto before=test.read(); mutation(test);
        try {auto now=test.read(); if(drift) unchanged(before,now);}
        catch(const std::runtime_error&){++count;return;}
        throw std::logic_error("missed image mutation");
    };
    reject([](Case& a){a.key++;});
    reject([](Case& a){std::swap(a.handles[0],a.handles[1]);});
    reject([](Case& a){a.rec[1].ptr++;});
    reject([](Case& a){a.k[1].name="writer/12/";});
    reject([](Case& a){a.k[2].proc[1]=2;});
    reject([](Case& a){a.k[0].bins[0]=nullptr;});
    reject([](Case& a){a.k[2].bins.pop_back();});
    reject([](Case& a){a.k[2].bins[1]=a.mem;});
    reject([](Case& a){a.rec[0].text[0]=8;});
    reject([](Case& a){a.mem[1].mode=Memory::Loading::DISCRETE;});
    reject([](Case& a){a.mem[2].payload.clear();});
    reject([](Case& a){a.mem[1].packed=4;});
    reject([](Case& a){a.mem[1].text=a.rec[1].text[0]=12;});
    reject([](Case& a){a.mem[4].count=1;});
    reject([](Case& a){a.mem[2].count=UINT32_MAX;});
    reject([](Case& a){a.mem[2].address=4;});
    reject([](Case& a){a.mem[1].address=a.mem[1].base=8;});
    reject([](Case& a){a.mem[2].n=2;});
    reject([](Case& a){a.mem[2].calls=2;});
    reject([](Case& a){a.mem[2].calls=0;});
    reject([](Case& a){a.mem[2].offset=1;});
    reject([](Case& a){a.mem[2].payload[1]^=1;},true);
    reject([](Case& a){std::swap(a.k[2].bins[1],a.k[2].bins[2]);},true);
    std::cout<<"5 processor records + SHA256 reference + identical recheck passed; "<<count<<" mutations rejected\n";
}
