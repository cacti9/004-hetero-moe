// Standalone: standard C++ only. Trace the same schedule templates as the kernels.
#include "kernels/jobs.hpp"
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>
#include <vector>

using namespace down_reuse;
void check(bool ok) { if (!ok) throw std::runtime_error("invariant failed"); }
static_assert(kt==72 && nt==160 && workers==110 && gate_overlap::a_page==512 && gate_overlap::b_page==1088);

enum Op {RA,RB,A,B,Fence,PA,PB,Clear,WA,WB,Mul,PopA,PopB,Commit,ReserveY,PushY,Release,WaitY,Write,Flush,PopY};
struct Event { Op op; unsigned arg=0, slot=0; bool operator==(const Event&) const = default; };
struct Trace {
    std::vector<Event> r,c,p,w;
    void reserve_a(unsigned n){r.push_back({RA,n});}
    void reserve_b(unsigned n){r.push_back({RB,n});}
    void read_a(unsigned page,unsigned i){r.push_back({A,page,i});}
    void read_b(unsigned page,unsigned i){r.push_back({B,page,i});}
    void barrier(){r.push_back({Fence});}
    void push_a(unsigned n){r.push_back({PA,n});}
    void push_b(unsigned n){r.push_back({PB,n});}
    void acquire_clear(){c.push_back({Clear});}
    void wait_a(unsigned n){c.push_back({WA,n});}
    void wait_b(unsigned n){c.push_back({WB,n});}
    void multiply(unsigned i){c.push_back({Mul,i});}
    void pop_a(unsigned n){c.push_back({PopA,n});}
    void pop_b(unsigned n){c.push_back({PopB,n});}
    void commit_pack_release(){
        c.push_back({Commit});
        p.insert(p.end(),{{ReserveY,1},{PushY,1},{Release}});
    }
    void store(unsigned n){w.insert(w.end(),{{WaitY,1},{Write,n},{Flush},{PopY,1}});}
    explicit Trace(Jobs j){read_jobs(*this,j); compute_jobs(*this,j.count); write_jobs(*this,j);}

    // Independent reference: exact page, slot, barrier, K order and job boundaries.
    void verify(unsigned core,unsigned wave,unsigned count) const {
        unsigned i=0,h=0,t=0;
        for(unsigned j=0;j<count;++j){
            unsigned n=core+110*(wave+j);
            check(c.at(h++)==Event{Clear});
            for(unsigned k=0;k<72;k+=8){
                check(r.at(i++)==Event{RA,8} && r.at(i++)==Event{RB,8});
                check(c.at(h++)==Event{WA,8} && c.at(h++)==Event{WB,8});
                for(unsigned s=0;s<8;++s){
                    check(r.at(i++)==Event{A,k+s,s} && r.at(i++)==Event{B,(k+s)*160+n,s});
                    check(c.at(h++)==Event{Mul,s});
                }
                check(r.at(i++)==Event{Fence} && r.at(i++)==Event{PA,8} && r.at(i++)==Event{PB,8});
                check(c.at(h++)==Event{PopA,8} && c.at(h++)==Event{PopB,8});
            }
            check(c.at(h++)==Event{Commit} && w.at(t+1)==Event{Write,n}); t+=4;
        }
        check(i==r.size() && h==c.size() && t==w.size() && p.size()==3*count);
    }
};

// Explore all interleavings of the four abstract streams. Fold NoC issue through
// barrier into publication, and represent UNPACK/MATH as one ordered consumer.
struct State {
    std::array<unsigned,4> pc{};
    unsigned a=0,b=0,y=0,commits=0,releases=0;
    auto operator<=>(const State&) const = default;
    bool step(Event e){
        switch(e.op){
        case RA:return a==0; case RB:return b==0;
        case PA:a+=e.arg;break; case PB:b+=e.arg;break;
        case WA:return a==8; case WB:return b==8;
        case PopA:a-=e.arg;break; case PopB:b-=e.arg;break;
        case Clear:return commits-releases<2;
        case Commit:++commits;break;
        case ReserveY:return commits>releases && y==0;
        case PushY:y+=e.arg;break; case Release:++releases;break;
        case WaitY:return y==1; case PopY:y-=e.arg;break;
        default:break;
        }
        check(a<=8 && b<=8 && y<=1 && releases<=commits); return true;
    }
};
size_t explore(const Trace& trace,unsigned count){
    const std::vector<Event>* streams[]={&trace.r,&trace.c,&trace.p,&trace.w};
    std::vector<State> todo(1); std::set<State> seen{State{}};
    unsigned ends=0;
    while(!todo.empty()){
        State s=todo.back(); todo.pop_back(); bool finished=true,progress=false;
        for(unsigned i=0;i<4;++i){
            if(s.pc[i]==streams[i]->size()) continue;
            finished=false; State t=s;
            if(!t.step(streams[i]->at(t.pc[i]++))) continue;
            progress=true;
            if(seen.insert(t).second) todo.push_back(t);
        }
        check(finished || progress);
        if(finished){
            check(!s.a && !s.b && !s.y && s.commits==count && s.releases==count); ++ends;
        }
    }
    check(ends==1); return seen.size();
}

using Word=uint16_t;
using Tile=std::array<Word,256>;
using Weight=std::array<uint8_t,1088>;
using Output=std::array<Tile,160>;
constexpr Word poison=0x7fc1;
Word exact(float f){
    if(f==0) return 0;
    unsigned bits=std::bit_cast<unsigned>(f);
    check(!(bits&65535)); return bits>>16;
}
unsigned face(unsigned row,unsigned col){return col/16*128+row*16+col%16;}
struct Fixture {
    std::array<Tile,72> x{};
    std::vector<Weight> b=std::vector<Weight>(72*160);
    Output oracle{};
    Fixture(){
        for(unsigned k=0;k<2304;++k){
            const bool neg=(k%3==1), twice=(k/32)%2;
            x[k/32][face(0,k%32)]=exact((neg?-1:1)*(twice?2:1));
            for(unsigned n=0;n<160;++n) for(unsigned col=0;col<32;++col){
                auto& page=b[k/32*160+n];
                unsigned block=(k%32/16*2+col/16)*16+k%16;
                // 5 is coprime to 2304; exactly 1152+n+1+col positive products
                // before the sign flip on all 50 second jobs.
                bool minus=(5*k+7*col)%2304 >= 1152+n+1+col;
                page[block]=127-twice;
                page[64+block*16+col%16]=64 | ((neg^minus^(n>=110))?128:0);
            }
        }
        for(int n=0;n<160;++n) for(int col=0;col<32;++col)
            oracle[n][face(0,col)]=exact((n<110?2:-2)*(n+1+col));
    }
};

// Replay one legal serialized order, using the traced page numbers. The packed
// decoder and FP32 dot never see the logical sign/threshold oracle above.
Output run(const Fixture& f,bool reuse,bool stale=false){
    Output out; for(auto& t:out)t.fill(poison);
    std::array<bool,160> seen{};
    for(unsigned wave=0;wave<(reuse?1:2);++wave) for(unsigned core=0;core<(wave?50:110);++core){
        auto jobs=plan(reuse,wave,core);
        Trace tr(jobs); tr.verify(core,wave,reuse && core<50 ? 2 : 1);
        unsigned ri=0,wi=0,job=0;
        std::array<std::array<float,256>,2> dst;
        for(auto& half:dst)half.fill(4.f);
        std::array<unsigned,8> xa{},xb{};
        for(auto e:tr.c){
            auto& acc=dst.at(job);
            if(e.op==Clear && !(stale && job==1)) acc.fill(0);
            if(e.op==WB){
                while(true){
                    auto m=tr.r.at(ri++);
                    if(m.op==A)xa.at(m.slot)=m.arg;
                    if(m.op==B)xb.at(m.slot)=m.arg;
                    if(m.op==PB)break;
                }
            }
            if(e.op==Mul){
                const auto& a=f.x.at(xa.at(e.arg)); const auto& b=f.b.at(xb.at(e.arg));
                for(unsigned k=0;k<32;++k)for(unsigned col=0;col<32;++col){
                    unsigned pos=(k/16*512+col/16*256+k%16*16+col%16);
                    int code=b[64+pos];
                    float weight=std::ldexp(float((code&127)*(code&128?-1:1)),int(b[pos/16])-133);
                    for(unsigned row=0;row<8;++row){
                        float x=std::bit_cast<float>(unsigned(a[face(row,k)])<<16);
                        acc[row*32+col]+=x*weight;
                    }
                }
            }
            if(e.op==Commit){
                unsigned n=tr.w.at(wi+1).arg; wi+=4;
                check(!seen.at(n)); seen[n]=true;
                for(unsigned i=0;i<256;++i)out[n][face(i/32,i%32)]=exact(acc[i]);
                ++job;
            }
        }
        check(ri==tr.r.size() && wi==tr.w.size());
    }
    for(bool v:seen)check(v);
    return out;
}

template<class T> void save(const char* name,const T& pages){
    static_assert(std::endian::native==std::endian::little);
    std::ofstream s(name,std::ios::binary); s.exceptions(std::ios::failbit|std::ios::badbit);
    for(auto& p:pages)s.write(reinterpret_cast<const char*>(&p),sizeof(p));
    s.close();
}
int main(){
    for(unsigned j:{1,2}){
        Trace tr({0,j}); tr.verify(0,0,j);
        std::cout<<j<<" jobs: "<<explore(tr,j)<<" reachable states, one drained terminal\n";
    }
    Fixture f;
    auto control=run(f,false),reuse=run(f,true),dirty=run(f,true,true);
    check(control==f.oracle && reuse==control);
    unsigned differences=0;
    for(unsigned n=0;n<160;++n)for(unsigned i=0;i<256;++i){
        check(reuse[n][i]!=poison && (dirty[n][i]!=reuse[n][i])==(n>=110));
        differences+=dirty[n][i]!=reuse[n][i];
    }
    save("hidden.bf16",f.x); save("down.bfp8",f.b); save("oracle.bf16",f.oracle);
    unsigned refused=0;
    for(unsigned fault=0;fault<7;++fault){
        Trace t({0,2});
        switch(fault){
        case 0:t.r[18]={PA,8};break; // missing fence
        case 1:t.r[9*21+3].arg=0;break; // wrong second B
        case 2:t.w[5].arg=0;break; // duplicate store
        case 3:t.c.erase(t.c.begin()+110);break; // missing second clear
        case 4:t.c[3].arg=1;break; // wrong slot
        case 5:t.r[0].arg=9;break; // oversize
        case 6:t.c.pop_back();break; // missing commit
        }
        try{t.verify(0,0,2);}catch(const std::exception&){++refused;}
    }
    check(refused==7);
    for(unsigned fault=0;fault<3;++fault){
        Trace t({0,2});
        if(fault==0)t.r.pop_back(); // missing final push
        if(fault==1)t.w.resize(4); // unconsumed second result
        if(fault==2)t.c.pop_back(); // pack waits on missing commit
        try{explore(t,2);}catch(const std::runtime_error&){++refused;}
    }
    check(refused==10);
    reuse[159].fill(poison); check(reuse!=f.oracle);
    reuse=f.oracle; reuse[50][16]=1; check(reuse!=f.oracle);
    std::cout<<"40960/40960 words match control and analytical oracle; poison and padding mutations detected; "
             <<differences<<" dirty second-half mismatches; "<<refused<<" invalid traces rejected\n";
}
