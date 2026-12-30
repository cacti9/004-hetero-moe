#include "benchmark.hpp"
#include "../expert_host/lifecycle.hpp"
#include <cassert>
#include <string>
#include <vector>

struct Mock {
    std::vector<std::string> events;
    std::string fail;
    int ticks=0, calls=0, validations=0;
    void event(std::string s) { events.push_back(s); if(s==fail) throw std::runtime_error(s); }
    void open(){event("open");} void build(){event("build");}
    bool has_device(){return true;}
    void upload(){event("upload");} void enqueue(unsigned i){event("e"+std::to_string(i));}
    void finish(){event("finish");} void validate(){++validations; event("validate");}
    void report(int first,int p50,int p95,int p99){assert(first==1&&p50==111&&p95==201&&p99==209);event("report");}
    void submit(){auto clock=[&]{event("clock"); if(calls++ % 2) ticks += calls/2; return ticks;}; bench::run(*this,clock);}
    void drain(){event("drain");} void release_work() noexcept {events.push_back("release");}
    bool close(){event("close"); return true;} void release_wrapper() noexcept {events.push_back("wrapper");}
    [[noreturn]] void fatal_close_failure(std::exception_ptr){std::terminate();}
};
int main(){
    Mock m; expert::run_session(m);
    size_t p=0; auto take=[&](std::string s){assert(p<m.events.size() && m.events[p++]==s);};
    take("open");take("build");take("upload");
    for(int n=0;n<211;++n){take("clock");for(int i=0;i<5;++i)take("e"+std::to_string(i));take("finish");take("clock");if(n==0)take("validate");}
    take("validate");take("report");take("drain");take("release");take("close");take("wrapper");assert(p==m.events.size());
    for(auto failure : {"upload","e0","e1","e2","e3","e4","finish","validate","report","drain"}) {
        Mock x; x.fail=failure; bool threw=false; try {expert::run_session(x);}catch(...){threw=true;} assert(threw);
        auto at=[&](const char* s){return std::find(x.events.begin(),x.events.end(),s);};
        assert(at("drain")!=x.events.end() && at("close")!=x.events.end());
        if(std::string(failure)=="drain") assert(at("close")<at("release"));
        else assert(at("release")<at("close"));
        assert(at("close")<at("wrapper"));
    }
}
