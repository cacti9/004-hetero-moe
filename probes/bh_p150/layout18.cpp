// T430: compile only against the pinned T003 CPU layout reader.
#include "basalt/kernels/cpu/expert_layout.hpp"
#include <fstream>
#include <iostream>
#include <sstream>
int main(int argc,char **argv) {
    using namespace basalt::kernels::cpu;
    if(argc!=2)return 1;
    std::ifstream f(argv[1]);std::ostringstream ss;ss<<f.rdbuf();std::string err;
    if(!expert_layout_load_text(ss.str(),40,384,err,5120,2304,10.f)){std::cerr<<err<<'\n';return 2;}
    const auto& a=expert_layout();uint64_t off=0;
    if(a.version!=8 || !a.native || a.max_blob!=11288064)return 3;
    for(int l=0;l<40;l++){
        if(!a.has_per_expert(l) || a.blob_bytes(l)!=11288064)return 4;
        for(int e=0;e<384;e++){
            auto g=a.gu_type(l,e),d=a.d_type(l,e);
            if(g!=a.up_type(l,e)||g<195||g>200||d<195||d>201||a.blob_offset(l,e)!=off)return 5;
            if(a.blob_size(l,e)!=uint64_t(5120*2304/128*(72+4*(g-192)+2*(d-192))+6*(5120+2304)))return 6;
            off+=a.blob_size(l,e);
        }
    }
    if(off!=153566576640ULL||off!=a.total)return 7;
    std::cout<<"PASS T003 v8 15360 blobs "<<off<<'\n';
}
