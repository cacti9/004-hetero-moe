// Host-only protocol and adversarial checks; not linked against CUDA or vendor kernels.
#include "checks.hpp"
#include <csignal>
#include <sys/wait.h>
#include <sys/resource.h>
#include <unistd.h>
using namespace checked;
namespace {
struct Mock {
    int fail_create=-1, fail_drop=-1, made=0, drops=0, drains=0;
    bool drain_failure=false, bad_order=false;
    int values[12]{};
    void* create(Kind,size_t) {
        if(made==fail_create) throw std::runtime_error("injected acquire");
        return &values[made++];
    }
    bool drain(void*) noexcept { ++drains; return !drain_failure; }
    bool release(Kind,void* p) noexcept {
        if(drains!=1 || p!=&values[made-1-drops]) bad_order=true;
        return drops++!=fail_drop;
    }
};
void allocations(Scope<Mock>& s) {
    for(Kind k:{Stream,Event,Event,Host,Device,Device,Device,Device,Device,Device}) s.get(k,1);
}
void faults() {
    // Every prefix rollback and every release failure; publication must be last.
    for(int f=0;f<=24;++f) {
        Mock api;
        if(f<10) api.fail_create=f;
        if(10<=f && f<20) api.fail_drop=f-10;
        api.drain_failure=f==22;
        int publish=0;
        bool ok=transaction(api,[&](Scope<Mock>& s){
            allocations(s);
            if(f==20) throw std::runtime_error("launch");
            if(f==21) throw std::runtime_error("sync");
        },[&]{++publish; return api.drops==10 && f!=23;});
        require(ok==(f==24) && publish==int(f>=23) && !api.bad_order,"false success/order");
        require(api.drains==int(api.made>0) && api.drops==(f==22?0:api.made),"cleanup");
    }
    // File-size limit causes ENOSPC-like short write/flush failure on a private file.
    const pid_t writer=fork(); require(writer>=0,"fork write");
    if(!writer) {
        signal(SIGXFSZ,SIG_IGN);
        FILE* file=std::tmpfile();
        rlimit lim{1,1};
        if(!file || setrlimit(RLIMIT_FSIZE,&lim)) _exit(2);
        _exit(flush_close(file,"partial output")?1:0);
    }
    int status=0;
    require(waitpid(writer,&status,0)==writer && WIFEXITED(status) && !WEXITSTATUS(status),"short write");
    // Mock non-returning launch; bounded watchdog reaps child, no success path.
    const pid_t child=fork(); require(child>=0,"fork hang");
    if(!child) {
        Mock api;
        alarm(1);
        transaction(api,[](Scope<Mock>& s){allocations(s); for(;;) pause();},[]{return true;});
        _exit(3);
    }
    require(waitpid(child,&status,0)==child && WIFSIGNALED(status) && WTERMSIG(status)==SIGALRM,"timeout");
}
template<class F> void reject(F f) {
    try { f(); } catch(const std::runtime_error&) { return; }
    throw std::runtime_error("corruption accepted");
}
void order() {
    Results good;
    int edges[4][2][5][5]={}, positions[4][2][5][5]={}, mode[4][2][5][5]={};
    for(int seq=0;seq<800;++seq) {
        auto k=key(seq);
        good.rows.push_back({k,10.,12.,double(seq)});
        ++positions[seq/200][k.rotate][k.arm][k.pos];
        if(seq%10<5) ++mode[seq/200][k.rotate][k.arm][k.pos];
        if(k.pos) ++edges[seq/200][k.rotate][key(seq-1).arm][k.arm];
    }
    for(int m=0;m<4;++m) for(int r:{0,1}) for(int i=0;i<5;++i) for(int j=0;j<5;++j) {
        require(edges[m][r][i][j]==(i==j?0:4),"predecessor");
        require(positions[m][r][i][j]==4 && mode[m][r][i][j]==2,"position/locality");
    }
    require(!good.csv().empty(),"result");
    auto bad=good;
    bad.rows.pop_back(); reject([&]{bad.csv();});
    bad=good; bad.rows[9]=bad.rows[8]; reject([&]{bad.csv();});
    bad=good; bad.rows[10].wall=NAN; reject([&]{bad.csv();});
    bad=good; bad.rows[10].offset=0; reject([&]{bad.csv();});
    bad=good; bad.rows[0].event*=5; reject([&]{bad.csv();});
}
void stress_mock() {
    Bytes raw(slice,255);
    Baseline b;
    for(int m:{1,2,4,8}) for(Arm a:{ONE_IQ,ONE_MX,ALL_IQ,SPLIT_IQ,MIXED}) {
        Rows ref(groups(a)*m*H);
        for(size_t j=0;j<ref.size();++j) ref[j]=float(j+1);
        b.compare(ref,m,a,0,true);
        reject([&]{b.compare(ref,m,a,0,true);});
        for(int shift=0;shift<copies;++shift) {
            std::fill(raw.begin(),raw.end(),255);
            auto v=ref;
            for(auto it=v.begin();it!=v.end();it+=H) std::rotate(it,it+shift,it+H);
            std::memcpy(raw.data()+pad,v.data(),v.size()*4);
            b.compare(output(raw.data(),m,a),m,a,shift);
            reject([&]{b.compare(v,m,a,(shift+1)%copies);});
            raw[pad+v.size()*4]=0;
            reject([&]{output(raw.data(),m,a);});
            raw[pad+v.size()*4]=255;
            std::memset(raw.data()+pad,255,4);
            reject([&]{output(raw.data(),m,a);});
        }
    }
}
}
int main() {
    faults(); order(); stress_mock();
    std::puts("CPU mock PASS: rollback, launch/sync, drain quarantine, release, output failure, timeout; 800-order balance and result rejection; 480 shifted/guard checks");
}
