// Standalone host-side group admission model; inputs are trusted host attestations.
#include "../pair_tree/protocol.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <vector>
using U = uint32_t;
struct Range { uint64_t start, size; };
bool fits(Range r, Range space) { return r.size && r.start >= space.start && r.start-space.start <= space.size && r.size <= space.size-(r.start-space.start); }
bool overlaps(Range a, Range b) { return a.start < b.start+b.size && b.start < a.start+a.size; }
struct Rank {
    std::vector<U> words; // exactly reader.cpp runtime ABI
    pair_tree::Layout layout;
    std::vector<U> accessor_a, accessor_b; // opaque exact host-provided accessor records
    U arm, capacity, physical, virtual_x, virtual_y, inverse_physical;
    uint64_t generation, x_identity, b_identity, output_identity;
    Range a_range,b_range, output_range, dram;
    U initial_cb0_ptr, initial_cb1_ptr;
    std::array<U,4> sem_id, sem_offset, sem_initial;
    std::vector<Range> other_l1;
};
bool validate(const std::vector<Rank>& ranks) {
    if(ranks.empty() || ranks.size()>pair_tree::G) return false;
    const auto& ref=ranks[0];
    if(ref.words.size()!=33) return false;
    for(size_t i=0;i<ranks.size();++i) {
        const auto& r=ranks[i]; const auto& w=r.words;
        if(w.size()!=33 || r.capacity<33 || r.arm!=2 || r.accessor_a.empty() || r.accessor_b.empty()) return false;
        pair_tree::Args a{}; a.a=w[0];a.b=w[1];a.n=w[2];a.k=w[3];a.nt=w[4];a.g=w[5];a.rank=w[6];
        for(unsigned j=0;j<4;++j) a.sem[j]=w[7+j];
        for(unsigned j=0;j<11;++j) { a.xy[j][0]=w[11+2*j];a.xy[j][1]=w[12+2*j]; }
        if(!pair_tree::valid(a,r.layout) || a.g!=ranks.size() || a.rank!=i) return false;
        if(r.generation==0 || r.generation!=ref.generation || r.x_identity==0 || r.x_identity!=ref.x_identity || r.b_identity==0 || r.b_identity!=ref.b_identity || r.x_identity==r.b_identity || !r.output_identity) return false;
        if(r.accessor_a!=ref.accessor_a || r.accessor_b!=ref.accessor_b || w[0]!=ref.words[0] || w[1]!=ref.words[1]) return false;
        if(r.a_range.start!=w[0] || r.b_range.start!=w[1] || r.a_range.size!=ref.a_range.size || r.b_range.size!=ref.b_range.size || r.a_range.size<160u*512u || r.b_range.size<160u*72u*1088u || !fits(r.a_range,r.dram) || !fits(r.b_range,r.dram) || !fits(r.output_range,r.dram) || overlaps(r.a_range,r.b_range) || overlaps(r.a_range,r.output_range) || overlaps(r.b_range,r.output_range)) return false;
        if(r.inverse_physical!=r.physical || r.virtual_x!=w[11+2*i] || r.virtual_y!=w[12+2*i]) return false;
        if(r.layout.cb0!=ref.layout.cb0 || r.layout.cb1!=ref.layout.cb1 || r.initial_cb0_ptr!=r.layout.cb0 || r.initial_cb1_ptr!=r.layout.cb1) return false;
        for(unsigned j=0;j<4;++j) if(r.sem_id[j]!=w[7+j] || r.sem_offset[j]!=r.layout.sem[j] || r.sem_offset[j]!=ref.layout.sem[j] || r.sem_id[j]!=ref.sem_id[j] || r.sem_initial[j]!=0) return false;
        std::array<Range,6> used{{{r.layout.cb0,r.layout.cb0_bytes},{r.layout.cb1,r.layout.cb1_bytes},{r.layout.sem[0],16},{r.layout.sem[1],16},{r.layout.sem[2],16},{r.layout.sem[3],16}}};
        for(auto other:r.other_l1) { if(!fits(other,{0,r.layout.l1_end})) return false; for(auto u:used) if(overlaps(other,u)) return false; }
        for(size_t j=0;j<i;++j) {
            const auto& p=ranks[j];
            if(r.physical==p.physical || (r.virtual_x==p.virtual_x && r.virtual_y==p.virtual_y) || w[2]==p.words[2] || r.output_identity==p.output_identity || overlaps(r.output_range,p.output_range)) return false;
        }
        for(unsigned j=0;j<22;++j) if(w[11+j]!=ref.words[11+j]) return false;
    }
    return true;
}
std::vector<Rank> fixture(unsigned g) {
    std::vector<Rank> v(g);
    for(unsigned i=0;i<g;++i) {
        auto& r=v[i]; r.words.assign(33,0); auto& w=r.words;
        w[0]=0x100000;w[1]=0x200000;w[2]=i;w[3]=160;w[4]=72;w[5]=g;w[6]=i;
        for(unsigned j=0;j<4;++j) w[7+j]=j+10;
        for(unsigned j=0;j<g;++j) { w[11+2*j]=j+1;w[12+2*j]=2; }
        r.layout={0,81920,81920,8704,{90624,90640,90656,90672},131072,true,true,true,true,true};
        r.accessor_a={1,2,3};r.accessor_b={4,5};r.arm=2;r.capacity=33;r.physical=i+100;r.virtual_x=i+1;r.virtual_y=2;r.inverse_physical=r.physical;
        r.generation=7;r.x_identity=1;r.b_identity=2;r.output_identity=1000+i;
        r.a_range={w[0],81920};r.b_range={w[1],160u*72u*1088u};r.output_range={0x1000000u+i*4096u,4096};r.dram={0,0x2000000};
        r.initial_cb0_ptr=0;r.initial_cb1_ptr=81920;
        for(unsigned j=0;j<4;++j) {r.sem_id[j]=j+10;r.sem_offset[j]=90624+j*16;r.sem_initial[j]=0;}
        r.other_l1={{100000,1024}};
    }
    return v;
}
int main() {
    unsigned tests=0; auto check=[&](const char* name,const std::vector<Rank>& v,bool expected){++tests;if(validate(v)!=expected){std::cerr<<"FAIL "<<name<<'\n';return false;}return true;};
    bool ok=true; for(unsigned g:{1u,2u,11u}) ok &= check("positive",fixture(g),true);
#define NEG(name, change) { auto v=fixture(11); change; ok &= check(name,v,false); }
    NEG("short ABI",v[2].words.pop_back()); NEG("capacity",v[2].capacity=32);
    NEG("rank",v[2].words[6]=3); NEG("geometry",v[2].words[3]=159); NEG("peer list",v[2].words[11]=55);
    NEG("duplicate mapping",v[2].physical=v[1].physical); NEG("round trip",v[2].inverse_physical=0);
    NEG("accessor",v[2].accessor_a[0]++); NEG("arm",v[2].arm=1); NEG("identity",v[2].x_identity++);
    NEG("generation",v[2].generation++); NEG("n ownership",v[2].words[2]=v[1].words[2]);
    NEG("output overlap",v[2].output_range=v[1].output_range); NEG("input range",v[2].b_range.size=64);
    NEG("sem mapping",v[2].sem_offset[0]++); NEG("sem initial",v[2].sem_initial[0]=1);
    NEG("cb layout",v[2].layout.cb0=64); NEG("cb pointer",v[2].initial_cb1_ptr++); NEG("other L1",v[2].other_l1[0].start=0);
    NEG("tail",v[2].words[32]=1); NEG("stale",v[2].layout.fresh=false);
#undef NEG
    std::cout<<tests<<" checks "<<(ok?"passed":"failed")<<'\n';return ok?0:1;
}
