// CPU fixture: compile the real observer against a memory-only device.
#include "diag19.hpp"
#include "bh_gsq_abi.h"
#include <cassert>
#include <fstream>
#include <stdexcept>
#include <string>
using diag19::K;
void require(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
struct Fixture {
    int T=1,layer=1,width=75;
    bool pf=false;
    std::vector<float> input=std::vector<float>(K,-3.5f);
    std::vector<uint16_t> x=std::vector<uint16_t>(K,0xc060), y=std::vector<uint16_t>(K);
    int active[1]={1},ids[150]{};
    struct Pair{int t;float w;};std::vector<Pair> groups[75];
    struct Stat{int calls=1;} counts[2][2];
    std::array<int,8> dec{};
    struct Card {
        struct {unsigned dn_tile_strip0[120],dn_tile_strips[120];}pool;
        struct Device {
            Fixture* s;
            int reads=0;
            void read_tile_l1(unsigned t,unsigned addr,void* dst,size_t n){
                ++reads;assert(t<120);
                if(addr==BH_GATHER_ADDR || addr==BH_INPUT_ADDR){
                    assert(!t && n==2*K);std::memcpy(dst,(addr==BH_GATHER_ADDR?s->y:s->x).data(),n);
                } else if(addr==BH_MOE_ACC_ADDR){
                    assert(n==(t<80?192:128));std::memset(dst,0,n);
                } else {
                    assert(!t && n==2*576*8 && (addr==BH_MOE_H_ADDR || addr==0xec000));
                    auto p=static_cast<uint16_t*>(dst);
                    for(int e=0;e<8;e++)for(int j=0;j<576;j++)
                        p[addr==BH_MOE_H_ADDR?((j/16)*8+e)*16+j%16:e*576+j]=e*576+j;
                }
            }
        }d;
    }card, *cards[2]={nullptr,&card};
    Fixture(){
        card.d.s=this;int offset=0;
        for(int t=0;t<120;t++){
            card.pool.dn_tile_strip0[t]=offset;
            card.pool.dn_tile_strips[t]=t<80?3:2;offset+=card.pool.dn_tile_strips[t];
        }
        assert(offset*16==K);
        ids[75]=381;ids[75+74]=35;groups[0]={{0,.25f}};groups[74]={{0,.125f}};
    }
#include "observe19.inc"
};
int main(){
    for(unsigned i=0;i<65536;i++)assert(diag19::nonfinite(i)==!std::isfinite(std::bit_cast<float>(i<<16)));
    Fixture s;s.observe19(1);assert(!s.card.d.reads);
    s.active[0]=0;s.y[0]=0x8000;assert(!diag19::inspect(s).inactive);
    s.y[0]=1;assert(diag19::inspect(s).inactive==1);s.active[0]=1;
    for(int j:{0,15,47,48,3839,3840,5118,5119})s.y[j]=j==47?0xff80:0x7fc1;
    auto a=diag19::inspect(s);assert(a.bad==8 && a.max_bf==3.5f && a.max_x==3.5f);
    s.observe19(1);assert(s.card.d.reads==12);
    std::string path=std::string(DIR19)+"/bad-"+std::to_string(getpid())+"-1-1.bin";
    std::ifstream f(path,std::ios::binary);diag19::Capture c;
    assert(f.read(reinterpret_cast<char*>(&c),sizeof c) && f.peek()==EOF);
    assert(c.seq==1 && c.layer==1 && c.count==2 && c.ids[0]==381 && c.ids[1]==35 && c.weights[0]==.25f && c.weights[1]==.125f);
    assert(std::equal(s.input.begin(),s.input.end(),c.input) && std::equal(s.y.begin(),s.y.end(),c.output));
    assert(!diag19::save(c));
    std::fill(s.y.begin(),s.y.end(),0x7f80);a=diag19::inspect(s);assert(a.bad==K && a.first[7]==7);
}
