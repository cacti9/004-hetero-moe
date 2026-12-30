#include "protocol.hpp"
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace pair_tree;
void check(bool x,const char* s){if(!x) throw std::runtime_error(s);}
// Independent byte oracle: synthetic DRAM depends on source page and byte offset.
uint8_t byte(unsigned kind,unsigned page,unsigned off){return (kind*71u+page*37u+off*13u+(off>>4))&255;}
struct Op {unsigned kind,page,slot;};
struct Mock {
 Args a; bool ar=false,br=false; unsigned na=0,nb=0,ac=0,bc=0,ab=0,bb=0;
 std::vector<uint8_t> av,bv; std::vector<Op> pending;
 explicit Mock(Args x):a(x){}
 void reserve_a(unsigned n){check(!ar&&(n==8||n==K),"A reserve");ar=true;na=n;av.assign(n*AP,0xcc);}
 void reserve_b(unsigned n){check(!br&&n==8,"B reserve");br=true;nb=n;bv.assign(n*BP,0xcc);}
 void read_a(unsigned p,unsigned s){check(ar&&s<na&&p<K,"A read");pending.push_back({0,p,s});++ab;}
 void read_b(unsigned p,unsigned s){check(br&&s<nb&&p<K*NT,"B read");pending.push_back({1,p,s});++bb;}
 void read_barrier(){for(auto o:pending){auto& v=o.kind?bv:av; unsigned size=o.kind?BP:AP; for(unsigned j=0;j<size;++j)v[o.slot*size+j]=byte(o.kind,o.page,j);}pending.clear();}
 void push_a(unsigned n){check(ar&&n==na,"A push");check(std::none_of(pending.begin(),pending.end(),[](Op o){return o.kind==0;}),"A undrained");for(unsigned i=0;i<n;++i)for(unsigned j=0;j<AP;++j)check(av[i*AP+j]==byte(0,ac+i,j),"A bytes/order");ac+=n;ar=false;}
 void push_b(unsigned n){check(br&&n==nb,"B push");check(std::none_of(pending.begin(),pending.end(),[](Op o){return o.kind==1;}),"B undrained");for(unsigned i=0;i<n;++i)for(unsigned j=0;j<BP;++j)check(bv[i*BP+j]==byte(1,(bc+i)*NT+a.n,j),"B bytes/order");bc+=n;br=false;}
 void finish(){check(!ar&&!br&&pending.empty()&&ac==K&&bc==K,"final CB ownership");check(ab==K&&bb==K,"DRAM page count");}
};
template<class F> void reject(F f,const char* name){try{f();}catch(const std::runtime_error&){std::cout<<"rejected "<<name<<'\n';return;}throw std::runtime_error(name);}
int main(){
 for(unsigned g=1;g<=G;++g)for(unsigned rank=0;rank<g;++rank)for(unsigned n: {0u,35u,71u}){
  Args a{};a.a=64;a.b=128;a.k=K;a.nt=NT;a.g=g;a.rank=rank;a.n=n;
  Mock w(a),s(a);pair_local::produce<true>(w,a);pair_local::produce<false>(s,a);w.finish();s.finish();
 }
 Args a{};a.n=3;
 reject([&]{Mock m(a);m.reserve_a(8);for(unsigned i=0;i<8;++i)m.read_a(i,i);m.push_a(8);},"undrained A");
 reject([&]{Mock m(a);m.reserve_b(8);for(unsigned i=0;i<8;++i)m.read_b(i*NT+a.n,i);m.push_b(8);},"undrained B");
 reject([&]{Mock m(a);m.reserve_a(8);for(unsigned i=0;i<8;++i)m.read_a((i+1)%8,i);m.read_barrier();m.push_a(8);},"A permutation");
 reject([&]{Mock m(a);m.reserve_b(8);for(unsigned i=0;i<8;++i)m.read_b(i*NT+a.n+1,i);m.read_barrier();m.push_b(8);},"B column");
 reject([&]{Mock m(a);m.reserve_a(8);m.reserve_a(8);},"double reserve");
 reject([&]{Mock m(a);pair_local::produce<false>(m,a);m.av[0]^=1;m.reserve_a(8);m.finish();},"leaked reservation");
 std::cout<<"whole-K and streaming: 198 matched rank/column cases passed; 160 A and 160 B pages per rank\n";
}
