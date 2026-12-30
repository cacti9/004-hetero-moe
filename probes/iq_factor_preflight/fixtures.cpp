#include "verify.hpp"
#include <iostream>
using namespace preflight;
// All addresses, paths and policy bits are inventions, never evidence or defaults.
static Snapshot example(unsigned rows) {
    Snapshot s{{rows,77,"/synthetic","/cache/",{false,true,true,true,true,"watch","san",{}}},
               1,2,3,4,5,6,65536,131072,{},{}};
    for(U i=0;i<5;i++) {
        auto e=spec[i]; bool short_tile=e.height==8;
        s.bindings[i]={e.id,100+i,1,200+i,65536+4096*i,e.page*e.depth,e.page,e.depth,e.format,
            e.height,32,short_tile?2u:4u,short_tile?8u:16u,16,short_tile,
            300+i,400+i,16384*(i+1),e.page*e.dram_pages,e.page,e.dram_pages,true,true,true};
    }
    s.kernels[0]={0,40,"/synthetic/reader.cpp","reader/1/",{2,512,2,320,2,4096},{16384,32768,49152},{4},true,true,true};
    s.kernels[1]={1,41,"/synthetic/writer.cpp","writer/2/",{2,1024,2,512},{65536,81920},{4},true,true,true};
    s.kernels[2]={2,42,"/synthetic/compute.cpp","compute/3/",{16,rows},{},{4,4,4},true,true,true};
    return s;
}
int main() {
    unsigned count=0;
    auto reject=[&](auto test){
        try {test();} catch(const std::runtime_error&) {++count;return;}
        throw std::logic_error("accepted malformed fixture");
    };
    for(unsigned rows:{1,8}) {
        const auto s=example(rows);
        verify(s); unchanged(s,s);
        auto mutate=[&](auto change){auto t=s;change(t);reject([&]{verify(t);});};
        mutate([](auto& t){t.policy.rows=2;});
        mutate([](auto& t){t.policy.guards.sanitizer=true;});
        mutate([](auto& t){t.program=0;});
        mutate([](auto& t){t.bindings[1].base+=32;});
        mutate([](auto& t){t.bindings[1].base=t.bindings[0].base+64;});
        mutate([](auto& t){t.bindings[0].base=t.l1_begin-64;});
        mutate([](auto& t){t.bindings[1].base=t.l1_end-64;});
        mutate([](auto& t){t.bindings[2].base=UINT64_MAX-63;});
        mutate([](auto& t){t.bindings[2].format=4;});
        mutate([](auto& t){t.bindings[2].index=0;});
        mutate([](auto& t){t.bindings[3].local_single=false;});
        mutate([](auto& t){t.bindings[4].ordinary_tile=false;});
        mutate([](auto& t){t.bindings[3].partial=0;});
        mutate([](auto& t){t.bindings[4].faces=4;});
        mutate([](auto& t){t.bindings[1].page=256;});
        mutate([](auto& t){t.bindings[1].depth=16;});
        mutate([](auto& t){t.bindings[0].dram+=32;});
        mutate([](auto& t){t.bindings[0].dram=UINT32_MAX-63;});
        mutate([](auto& t){t.bindings[0].dram_bytes--;});
        mutate([](auto& t){t.bindings[1].allocation=t.bindings[0].allocation;});
        mutate([](auto& t){t.bindings[2].replicated_dram=false;});
        mutate([](auto& t){t.kernels[0].handle=1;});
        mutate([](auto& t){t.kernels[0].correct_role=false;});
        mutate([](auto& t){t.kernels[2].plain=false;});
        mutate([](auto& t){t.kernels[2].single=false;});
        mutate([](auto& t){t.kernels[2].cta[1]=9-t.policy.rows;});
        mutate([](auto& t){t.kernels[2].full_name="compute/../";});
        mutate([](auto& t){t.kernels[2].text.pop_back();});
        mutate([](auto& t){t.kernels[2].text[0]=0;});
        mutate([](auto& t){std::swap(t.kernels[1].rta[0],t.kernels[1].rta[1]);});
        mutate([](auto& t){t.kernels[0].rta.pop_back();});
        auto drift=[&](auto change){auto t=s;change(t);verify(t);reject([&]{unchanged(s,t);});};
        drift([](auto& t){++t.bindings[1].generation;});
        drift([](auto& t){t.bindings[4].base+=64;});
        drift([](auto& t){++t.build_key;});
        drift([](auto& t){++t.workload;});
        auto actual=s.policy.guards;
        actual.sanitizer=true; reject([&]{guard(s.policy,actual);});
        actual.sanitizer=false; actual.watcher=false; reject([&]{guard(s.policy,actual);});
        actual.watcher=true; actual.disabled.insert("noc"); reject([&]{guard(s.policy,actual);});
    }
    std::cout<<"M1/M8 synthetic accepted; rejected "<<count<<" negative cases\n";
}
