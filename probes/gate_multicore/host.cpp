// Offline-only mapping validator; no TT runtime, discovery, or device path.
#include <cstdint>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
constexpr unsigned KT=160, NT=72;
static unsigned face(unsigned r,unsigned c) { return (2*(r/16)+c/16)*256+(r%16)*16+c%16; }
int main(int argc,char**argv) try {
    if(argc!=3) throw std::runtime_error("usage: host GRID_X GRID_Y");
    auto parse=[](const char* s) { std::string v(s); size_t p=0; auto n=std::stoul(v,&p); if(p!=v.size()||n==0||n>1024) throw std::runtime_error("invalid grid"); return unsigned(n); };
    unsigned gx=parse(argv[1]), gy=parse(argv[2]);
    if(uint64_t(gx)*gy<NT) throw std::runtime_error("grid has fewer than 72 logical workers");
    std::set<unsigned> slots, pages, faces;
    for(unsigned r=0;r<32;r++) for(unsigned c=0;c<32;c++) faces.insert(face(r,c));
    if(faces.size()!=1024 || *faces.rbegin()!=1023) throw std::runtime_error("face mapping is not bijective");
    for(unsigned nt=0;nt<NT;nt++) {
        unsigned x=nt%gx,y=nt/gx; if(x>=gx||y>=gy) throw std::runtime_error("core outside grid");
        if(!slots.insert(nt).second) throw std::runtime_error("overlapping output slot");
        for(unsigned kt=0;kt<KT;kt++) if(!pages.insert(kt*NT+nt).second) throw std::runtime_error("overlapping B page");
    }
    if(slots.size()!=NT||pages.size()!=KT*NT||*pages.rbegin()!=KT*NT-1) throw std::runtime_error("incomplete mapping");
    std::cout<<"offline grid="<<gx<<"x"<<gy<<" cores=72 slots=72 B_pages=11520 face_positions=1024\n";
    return 0;
} catch(const std::exception&e) { std::cerr<<e.what()<<'\n'; return 1; }
