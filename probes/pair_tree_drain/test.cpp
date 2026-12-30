#include "protocol.hpp"
#include <array>
#include <condition_variable>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <thread>
#include <vector>
using namespace pair_tree;
void check(bool ok,const char* why){if(!ok) throw std::runtime_error(why);}
struct Shared {
 std::mutex m; std::condition_variable cv;
 unsigned sem[11][4]{}, pages[11][K]{}, pulled=0; bool published[11]{};
};
struct Mock {
 Shared& s; Args a; bool ar=false,br=false, first_ready=false; unsigned blocks=0, ready_pending=99;
 std::array<unsigned,8> b{}; std::vector<std::pair<unsigned,unsigned>> pending;
 Mock(Shared& shared, Args args):s(shared),a(args){}
 void reserve_a(unsigned n){check(n==K&&!ar,"A reservation"); ar=true;}
 void reserve_b(unsigned n){check(n==8&&!br,"B reservation"); br=true;}
 void read_a(unsigned p,unsigned slot){check(ar&&p==slot&&slot<K,"A read"); std::lock_guard<std::mutex> l(s.m); s.pages[a.rank][slot]=p+1;}
 void read_b(unsigned p,unsigned slot){check(br&&slot<8,"B read"); pending.emplace_back(p,slot);}
 void read_barrier(){for(auto [p,slot]:pending)b[slot]=p; pending.clear();}
 void atomic_barrier(){}
 void wait(unsigned word,unsigned val){
  if(word==0&&!first_ready){first_ready=true;ready_pending=pending.size();}
  std::unique_lock<std::mutex> l(s.m); s.cv.wait(l,[&]{return s.sem[a.rank][word]>=val;});
  check(s.sem[a.rank][word]==val,"counter target");
 }
 void inc(unsigned p,unsigned word){std::lock_guard<std::mutex> l(s.m); ++s.sem[p][word];s.cv.notify_all();}
 void pull(unsigned p,unsigned k,unsigned n){
  std::lock_guard<std::mutex> l(s.m); check(ar&&!s.published[p]&&n<=32&&k+n<=K,"source lifetime");
  for(unsigned i=k;i<k+n;++i){check(s.pages[p][i]==i+1,"source page");s.pages[a.rank][i]=s.pages[p][i];++s.pulled;}
 }
 void push_a(unsigned n){
  std::lock_guard<std::mutex> l(s.m); check(ar&&n==K,"A publication reservation");
  check(s.pulled==K*(a.g-1),"A published before all pulls");
  for(unsigned i=0;i<K;++i)check(s.pages[a.rank][i]==i+1,"A publication content");
  s.published[a.rank]=true;ar=false;
 }
 void push_b(unsigned n){
  check(br&&n==8&&pending.empty(),"B publication before drain or reservation");
  for(unsigned i=0;i<8;++i)check(b[i]==(blocks*8+i)*NT+a.n,"B publication content");
  ++blocks;br=false;
 }
};
Args args(unsigned g,unsigned rank){Args a{};a.a=64;a.b=128;a.n=rank;a.k=K;a.nt=NT;a.g=g;a.rank=rank;for(unsigned i=0;i<4;++i)a.sem[i]=i;for(unsigned i=0;i<g;++i){a.xy[i][0]=i+1;a.xy[i][1]=1;}return a;}
template<bool Drain, bool Original=false> void run(unsigned g){
 Shared s; std::vector<std::thread> threads;
 for(unsigned i=0;i<g;++i)threads.emplace_back([&,i]{Mock m{s,args(g,i)};if constexpr (Original) pair_tree::produce(m,m.a); else pair_tree_drain::produce<Drain>(m,m.a);check(m.blocks==20&&!m.ar&&!m.br&&m.pending.empty(),"final ownership");check(m.ready_pending==(Drain?0u:8u),"READY ordering");});
 for(auto& t:threads)t.join();
 for(unsigned i=0;i<g;++i){unsigned c=2*i+1,count=(c<g)+(c+1<g);check(s.sem[i][0]==count&&s.sem[i][2]==count&&s.sem[i][1]==(i?1u:0u)&&s.sem[i][3]==(i?1u:0u),"final counters");check(s.published[i],"missing A publication");}
}
template<class F> void rejects(F f,const char* name){try{f();}catch(const std::runtime_error&){std::cout<<"rejected "<<name<<'\n';return;}throw std::runtime_error(name);}
int main(){
 for(unsigned g=1;g<=11;++g){run<true>(g);run<false>(g);run<false,true>(g);std::cout<<"g="<<g<<" drain, successor overlap and T234 passed\n";}
 {Shared s; Mock m{s,args(1,0)};m.reserve_b(8);for(unsigned i=0;i<8;++i)m.read_b(i*NT,i);rejects([&]{m.push_b(8);},"undrained B publication");}
 {Shared s; Mock m{s,args(1,0)};m.reserve_b(8);rejects([&]{m.reserve_b(8);},"double B reserve");}
 {Shared s; Mock m{s,args(2,0)};m.reserve_a(K);rejects([&]{m.push_a(K);},"early A publication");}
 {Shared s; Mock m{s,args(2,0)};m.reserve_a(K);s.published[1]=true;rejects([&]{m.pull(1,80,1);},"pull after source release");}
 {Shared s; Mock m{s,args(1,0)};m.reserve_b(8);for(unsigned i=0;i<8;++i)m.read_b((i+1)*NT,i);m.read_barrier();rejects([&]{m.push_b(8);},"wrong B index");}
}
