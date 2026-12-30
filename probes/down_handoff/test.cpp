// CPU-only trace of the actual schedule, not a simulator of LLK instructions.
#include "kernels/handoff.hpp"
#include <array>
#include <iostream>
#include <set>
#include <stdexcept>
#include <vector>

void check(bool ok) { if(!ok) throw std::runtime_error("handoff invariant"); }

enum Op {Clear,Dot,Commit,Wait,Pack,Push,Release,Store};
struct Trace {
    std::vector<Op> math,pack,writer;
    unsigned k=0;
    void acquire_clear(){check(!k); math.push_back(Clear);}
    void wait_a(unsigned n){check(n==8 && k%8==0);}
    void wait_b(unsigned n){wait_a(n);}
    void multiply(unsigned i){check(i==k%8); ++k;}
    void pop_a(unsigned n){wait_a(n);}
    void pop_b(unsigned n){wait_a(n);}
    void commit_wait(){check(!k); math.push_back(Commit); pack.push_back(Wait);}
    void release(){pack.push_back(Release);}
    void commit_pack_release(){
        check(k==72); k=0; math.push_back(Dot);
        commit_wait(); pack.push_back(Pack); pack.push_back(Push); release();
        writer.push_back(Store);
    }
    explicit Trace(unsigned jobs){
        down_handoff::run(*this,jobs);
        check(!k && math.size()==jobs*3+4 && pack.size()==jobs*4+4 && writer.size()==jobs);
    }
    void drop_tail(){math.resize(math.size()-2); pack.resize(pack.size()-2);}
};

// Integer sentinels stand for valid accumulator rows. Invalidation means a
// subsequent accumulating dot sees zero, NOT that raw storage has been erased.
struct State {
    std::array<unsigned,3> pc{};
    unsigned posted=0,released=0,stored=0;
    bool writing=false,reading=false;
    int cb=0;
    std::array<int,2> half{313,-271};
    auto operator<=>(const State&) const = default;
};
int expected(unsigned index){return index==0 ? 17 : -29;}
struct Counts { unsigned states=0,overlap=0,blocked=0; };
Counts explore(const Trace& trace,unsigned jobs,unsigned start,bool bypass=false){
    const std::vector<Op>* streams[]={&trace.math,&trace.pack,&trace.writer};
    std::vector<State> todo(1); std::set<State> seen{State{}};
    Counts counters; unsigned ends=0;
    while(!todo.empty()){
        auto s=todo.back(); todo.pop_back(); ++counters.states;
        check(s.released<=s.posted && s.posted-s.released<=2);
        auto mh=(s.posted+start)%2,ph=(s.released+start)%2;
        if(s.reading && s.writing){check(mh!=ph); ++counters.overlap;}
        bool done=true,progress=false;
        for(unsigned i=0;i<3;++i){
            if(s.pc[i]==streams[i]->size()) continue;
            done=false; State t=s;
            switch(streams[i]->at(t.pc[i]++)){
            case Clear:
                if(!bypass && s.posted-s.released==2){++counters.blocked;continue;}
                check(!s.writing && (s.posted==s.released || mh!=ph));
                t.writing=true; t.half[mh]=0; break;
            case Dot:
                check(s.writing && s.posted<jobs); t.half[mh]+=expected(s.posted); break;
            case Commit:
                check(s.writing); ++t.posted; t.writing=false; break;
            case Wait:
                if(s.posted==s.released)continue;
                check(!s.reading); t.reading=true; break;
            case Pack:
                if(s.cb) continue; // one output credit
                check(s.reading && s.released<jobs && s.half[ph]==expected(s.released)); break;
            case Push:
                check(s.reading && !s.cb && s.released<jobs); t.cb=s.half[ph]; break;
            case Release:
                check(s.reading && s.half[ph]==(s.released<jobs?expected(s.released):0));
                ++t.released; t.reading=false; break;
            case Store:
                if(!s.cb)continue;
                check(s.cb==expected(s.stored)); ++t.stored; t.cb=0; break;
            }
            progress=true;
            if(seen.insert(t).second)todo.push_back(t);
        }
        check(done || progress);
        if(done){
            ++ends; check(!s.writing && !s.reading && !s.cb && s.stored==jobs && s.posted==s.released);
            // No implicit clear on either half before the successor accumulates.
            for(int residual:s.half)check(residual+43==43);
            check(s.posted==jobs+2);
        }
    }
    check(ends==1 && counters.overlap && counters.blocked);
    return counters;
}

int main(){
    unsigned refused=0;
    for(unsigned jobs:{1,2})for(unsigned start:{0,1}){
        auto counts=explore(Trace(jobs),jobs,start);
        std::cout<<jobs<<" jobs, initial half "<<start<<": "<<counts.states<<" states, "<<counts.overlap
                 <<" MATH/PACK overlaps, "<<counts.blocked<<" full stalls, one drained clean terminal\n";
        for(unsigned fault=0;fault<7;++fault){
            Trace bad(jobs);
            switch(fault){
            case 0:bad.drop_tail(); bad.drop_tail();break; // original T121
            case 1:bad.drop_tail();break;
            case 2:bad.math.pop_back();break; // missing commit
            case 3:bad.pack.pop_back();break; // missing release
            case 4:bad.pack.erase(bad.pack.end()-2);break; // missing wait
            case 5:bad.pack.insert(bad.pack.end()-1,Pack);break; // accidental output
            case 6:break; // bypass full wait
            }
            try{explore(bad,jobs,start,fault==6);}catch(const std::runtime_error&){++refused;}
        }
    }
    check(refused==28);
    std::cout<<refused<<"/28 defective handoffs rejected\n";
}
