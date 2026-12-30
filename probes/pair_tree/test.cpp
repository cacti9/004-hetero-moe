#include "protocol.hpp"
#include <array>
#include <cassert>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <vector>
using namespace pair_tree;
struct Shared { std::mutex m; std::condition_variable cv; int sem[11][4]{}; int pages[11][160]{}; };
struct Mock {
 Shared& s; Args a; int b[8]{}; bool ar=false,br=false; unsigned blocks=0;
 void reserve_a(unsigned n){assert(n==K&&!ar); ar=true;}
 void reserve_b(unsigned n){assert(n==8&&!br); br=true;}
 void read_a(unsigned p,unsigned slot){assert(ar&&p==slot); std::lock_guard<std::mutex> l(s.m); s.pages[a.rank][slot]=p+1;}
 void read_b(unsigned p,unsigned slot){assert(br&&slot<8); b[slot]=p;}
 void read_barrier(){} void atomic_barrier(){}
 void wait(unsigned word,unsigned val){std::unique_lock<std::mutex> l(s.m); s.cv.wait(l,[&]{return s.sem[a.rank][word]>=int(val);}); assert(s.sem[a.rank][word]==int(val));}
 void inc(unsigned p,unsigned word){std::lock_guard<std::mutex> l(s.m); ++s.sem[p][word]; s.cv.notify_all();}
 void pull(unsigned p,unsigned k,unsigned n){std::lock_guard<std::mutex> l(s.m); assert(n<=32); for(unsigned i=k;i<k+n;++i){assert(s.pages[p][i]==int(i+1)); s.pages[a.rank][i]=s.pages[p][i];}}
 void push_a(unsigned n){assert(ar&&n==K); std::lock_guard<std::mutex> l(s.m); for(unsigned i=0;i<K;++i) assert(s.pages[a.rank][i]==int(i+1)); ar=false;}
 void push_b(unsigned n){assert(br&&n==8); for(unsigned i=0;i<8;++i) assert(b[i]==int((blocks*8+i)*NT+a.n)); ++blocks; br=false;}
};
Args args(unsigned g,unsigned rank){Args a{}; a.a=64;a.b=128;a.n=rank;a.k=K;a.nt=NT;a.g=g;a.rank=rank; for(unsigned i=0;i<4;++i)a.sem[i]=i; for(unsigned i=0;i<g;++i){a.xy[i][0]=i+1;a.xy[i][1]=1;} return a;}
Layout layout(){return {0, K*AP, K*AP, 8*BP,{90624,90640,90656,90672},100000,true,true,true,true,true};}
int main(){
 auto a=args(11,0); auto l=layout(); assert(valid(a,l));
 auto bad=a; bad.k=72; assert(!valid(bad,l)); bad=a; bad.rank=11; assert(!valid(bad,l)); bad=a; bad.n=72; assert(!valid(bad,l)); bad=a; bad.sem[1]=bad.sem[0]; assert(!valid(bad,l)); bad=a; bad.xy[1][0]=bad.xy[0][0]; assert(!valid(bad,l));
 auto x=l; x.cb0_bytes-=512; assert(!valid(a,x)); x=l; x.sem[0]=x.cb1; assert(!valid(a,x)); x=l; x.zero=false; assert(!valid(a,x)); x=l; x.uniform=false; assert(!valid(a,x));
 for(unsigned g: {1u,2u,11u}) { Shared s; std::vector<std::thread> ts; for(unsigned i=0;i<g;++i) ts.emplace_back([&,i]{Mock m{s,args(g,i)}; produce(m,m.a); assert(m.blocks==20);}); for(auto& t:ts)t.join(); }
}
