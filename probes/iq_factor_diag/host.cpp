// Compile both ways. Main is offline only; no device entry point or discovery.
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <vector>
#ifndef CPU_ONLY
#include "factory.hpp"
#endif

namespace diag {
using Words = std::vector<uint32_t>;
struct Fixture { Words x,v,side,trace,y; };
#include "vectors.hpp"
static_assert(std::endian::native == std::endian::little);
void need(bool ok, const char* msg) { if (!ok) throw std::runtime_error(msg); }
uint16_t half(const Words& v, unsigned i) { return v.at(i/2) >> (16*(i%2)); }
float fp(uint32_t u) { return std::bit_cast<float>(u); }
unsigned tile(unsigned r,unsigned c) { return c/16*128 + r*16 + c%16; }
struct Capture { Words trace, y; };

// Zero sign is immaterial. T111 stores RNE; BH wide-Dest golden is nearest ties away.
void validate(const Fixture& f,const Capture& got,bool verbose) {
    need(got.trace.size()==1024 && got.y.size()==128,"wrong capture size");
    std::array<unsigned,4> wrong{};
    unsigned signed_zero_f=0,signed_zero_b=0;
    unsigned ties=0,bad_ties=0,bad_other=0,trunc_bad=0,away_bad=0;
    for(unsigned i=0;i<1024;++i) {
        if(fp(f.trace[i])!=fp(got.trace[i])) ++wrong[i/256];
        else if(f.trace[i]!=got.trace[i]) ++signed_zero_f;
        if(i<768) continue;
        unsigned j=i-768;
        uint32_t u=f.trace[i];
        unsigned expect=half(f.y,j),actual=half(got.y,j);
        bool tie=(u&65535)==32768;
        bool mismatch=fp(actual<<16)!=fp(expect<<16);
        if(!mismatch && actual!=expect) ++signed_zero_b;
        ties+=tie; bad_ties+=tie&&mismatch; bad_other+=!tie&&mismatch;
        trunc_bad+=fp(actual<<16)!=fp(u&0xffff0000u);
        away_bad+=fp(actual<<16)!=fp((u+32768u)&0xffff0000u);
        if(verbose && tie) std::cout<<" tie[r="<<(j%128)/16<<",n="<<16*(j/128)+j%16<<"]="
            <<std::hex<<actual<<"/rne="<<expect<<std::dec;
    }
    if(verbose) std::cout<<" FP32_bad(prefix7,prefix8,p15,final)="<<wrong[0]<<","<<wrong[1]<<","<<wrong[2]<<","<<wrong[3]
        <<" zero_sign_diff(f,b)="<<signed_zero_f<<","<<signed_zero_b<<" ties="<<ties<<" BF16_bad(rne_tie,rne_other,trunc,nearest_away)="<<bad_ties<<","<<bad_other
        <<","<<trunc_bad<<","<<away_bad<<'\n';
    need(!wrong[0]&&!wrong[1]&&!wrong[2]&&!wrong[3],"FP32 correction diagnostic failed");
    need(!away_bad,"BF16 differs from pinned Blackhole wide-Dest pack golden");
}

#ifndef CPU_ONLY
// Only for integration into a separately reviewed harness. No open/close, selection or CLI.
void capture_once(distributed::MeshDevice& dev,const std::string& kernels,unsigned rows,Capture& got) {
    need(rows==1||rows==8,"unsupported rows");
    auto w=build(dev,kernels,rows);
    const Fixture& f=rows==1?r1:r8;
    auto& q=dev.mesh_command_queue();
    got.trace.assign(1024,0x7fc10000u); got.y.assign(128,0x7fc17fc1u);
    try {
        distributed::EnqueueWriteMeshBuffer(q,w.x,f.x,true);
        distributed::EnqueueWriteMeshBuffer(q,w.v,f.v,true);
        distributed::EnqueueWriteMeshBuffer(q,w.side,f.side,true);
        distributed::EnqueueWriteMeshBuffer(q,w.trace,got.trace,true);
        distributed::EnqueueWriteMeshBuffer(q,w.y,got.y,true);
        distributed::EnqueueMeshWorkload(q,*w.launch,false);
        distributed::Finish(q);
        distributed::EnqueueReadMeshBuffer(q,got.trace,w.trace,true);
        distributed::EnqueueReadMeshBuffer(q,got.y,w.y,true);
    } catch (...) {
        try { distributed::Finish(q); } catch (...) { std::cerr<<"T112 queue drain failed\n"; }
        throw;
    }
    validate(f,got,true);
}
#endif

// CPU replay using actual tiled input words; independent of T111 integer reference.
Capture replay(const Fixture& f,unsigned rows,unsigned fault) {
    need(f.x.size()==2048 && f.v.size()==1280 && f.side.size()==2048 &&
        f.trace.size()==1024 && f.y.size()==128,"fixture dimensions");
    Capture o{Words(1024),Words(128)};
    for(unsigned r=0;r<8;++r) for(unsigned n=0;n<32;++n) {
        unsigned t=tile(r,n);
        float y=0,prev=0;
        for(unsigned g=0;g<16;++g) {
            unsigned slab=g/8,pair=(g%8)/2,parity=g%2;
            unsigned col=16*(n/16)+2*(n%2), lane=n%16/2;
            unsigned base=1024*slab+(4*pair+(col&16))*16+2*lane+n%2;
            float a=fp(f.side.at(base+32*parity));
            float delta=fp(f.side.at(base+32*parity+16));
            float sum=fp(f.side.at(1024*slab+512+(4*pair+16*parity+r%4)*16+2*lane+r/4));
            float p=0,check_sum=0;
            unsigned page=(fault==4 && g>=8)?g%8:g;
            for(unsigned k=0;k<32;++k) {
                float x=fp(uint32_t(half(f.x,g*256+tile(r,k)))<<16);
                unsigned face=(k/16)*2+n/16, row=face*16+k%16;
                unsigned code=f.v.at(page*80+16+row)>>(2*(n%16))&3;
                unsigned e=f.v.at(page*80+row/4)>>(8*(row%4))&255;
                need(code!=2 && (code?e==127:(e==127||e==0)),"noncanonical ternary input");
                check_sum+=x; p+=x*(code==3?-1:int(code));
            }
            need(check_sum==sum && (r<rows || (sum==0 && p==0)),"bad activation or row sums");
            if(fault==1 || (fault==2 && g==8)) p+=prev;
            if(fault==3 && g==8) y=0;
            if(fault==5) delta=0;
            prev=p;
            y+=a*(p+delta*sum);
            if(g==7 || g==8) o.trace[t+(g-7)*256]=std::bit_cast<uint32_t>(y);
        }
        o.trace[t+512]=std::bit_cast<uint32_t>(prev);
        uint32_t u=std::bit_cast<uint32_t>(y);
        o.trace[t+768]=u;
        if(!fault) need(half(f.y,t)==((u+32767+((u>>16)&1))>>16),"T111 BF16 RNE");
        uint32_t rounded=(u>>16)+((u>>15)&1); // finite normal or +0 only
        o.y[t/2]|=rounded<<(16*(t%2));
    }
    return o;
}
void check(unsigned rows) {
    const auto& f=rows==1?r1:r8;
    auto good=replay(f,rows,0);
    std::cout<<"CPU rows="<<rows;
    validate(f,good,true);
    unsigned negatives=rows==8?11:10;
    for(unsigned i=1;i<=negatives;++i) {
        auto bad=i<=5?replay(f,rows,i):good;
        if(i>=6&&i<=9) bad.trace[(i-6)*256]=0x7fc10000;
        if(i==10) bad.y[0]=0x7fc17fc1;
        if(i==11) bad.y=f.y; // RNE differs on four ties for M8
        bool rejected=false;
        try { validate(f,bad,false); } catch(const std::runtime_error&) { rejected=true; }
        need(rejected,"missed negative");
    }
    std::cout<<negatives<<" negatives rejected\n";
}
}
int main(int argc,char** argv) {
    if(argc!=2 || std::string_view(argv[1])!="--offline-check") {
        std::cerr<<"only --offline-check; no device mode\n"; return 2;
    }
    try { diag::check(1); diag::check(8); }
    catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
