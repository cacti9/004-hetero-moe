#include "protocol.hpp"
#include "../expert_host/lifecycle.hpp"
#include <cassert>
#include <iostream>
#include <string>
#include <vector>

struct Mock {
    std::string fail;
    std::vector<std::string> events;
    int64_t tick=0;
    void log(std::string e){events.push_back(e); if(e==fail)throw std::runtime_error(e);}
    void open(){log("open");} void build(){log("build");}
    bool has_device(){return true;}
    void poison(unsigned a,std::string_view s){log("p"+std::to_string(a)+std::string(s));}
    void enqueue(unsigned a,unsigned i){log("e"+std::to_string(a)+std::to_string(i));}
    void finish(){log("finish");}
    void validate(unsigned a,std::string_view s){log("v"+std::to_string(a)+std::string(s));}
    void submit(){
        log("upload");
        auto r=timing::run(*this,[&]{log("clock");return fail=="zero"?0:++tick;});
        for(auto& arm:r.ns)for(auto n:arm)assert(n==1);
        log("report");
    }
    void drain(){log("drain");}
    void release_work() noexcept {events.push_back("release");}
    bool close(){log("close");return fail!="false";}
    void release_wrapper() noexcept {events.push_back("wrapper");}
    [[noreturn]] void fatal_close_failure(std::exception_ptr){events.push_back("fatal");throw std::runtime_error("fatal");}
};
int main(){
    Mock m;expert::run_session(m);
    size_t k=0;auto want=[&](std::string s){assert(m.events.at(k++)==s);};
    want("open");want("build");want("upload");
    for(unsigned i=0;i<212;++i){
        std::string phase=i==0?"pre":i==1?"reverse":i==211?"post":"";
        for(unsigned a:{i%2,1-i%2}){
            want("p"+std::to_string(a)+phase);want("clock");
            if(a)want("e10");else {want("e00");want("e01");}
            want("finish");want("clock");want("v"+std::to_string(a)+phase);
        }
    }
    want("report");want("drain");want("release");want("close");want("wrapper");assert(k==m.events.size());
    unsigned refused=0;
    for(std::string fault:{"upload","p0pre","p1post","e00","e01","e10","finish","v1pre","v0reverse","v0post","zero","report","drain","close","false"}){
        Mock bad; bad.fail=fault;
        try{expert::run_session(bad);}catch(const std::runtime_error&){++refused;}
        auto& v=bad.events;
        if(fault=="close"||fault=="false")assert(v.back()=="fatal" && v[v.size()-2]=="close");
        else {
            assert(v.back()=="wrapper" && v[v.size()-4]=="drain");
            assert(v[v.size()-3]==(fault=="drain"?"close":"release"));
            assert(v[v.size()-2]==(fault=="drain"?"release":"close"));
        }
    }
    assert(refused==15);std::cout<<"424 arm boundaries verified; 15 lifecycle failures rejected\n";
}
