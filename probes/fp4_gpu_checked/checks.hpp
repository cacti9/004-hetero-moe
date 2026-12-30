#pragma once
#include "fixture.hpp"
#include <cstdio>
#include <string>
#include <sstream>
#include <iomanip>

namespace checked {
using namespace fixture;
constexpr int pad=256;
constexpr size_t set_bytes=G*bytes(19)+bytes(39);
constexpr size_t out_bytes=M*G*H*sizeof(float), slice=out_bytes+2*pad;
constexpr size_t scratch_bytes=967680, q_bytes=M*H/32*36;
constexpr size_t plan_step=512+2*pad;
enum Kind { Stream, Event, Device, Host };
// Only one owner per handle. Never throw on rollback. On drain failure do not
// release possibly live storage: fail and require external process containment.
template<class API> struct Owner {
    API* api=nullptr;
    Kind kind=Device;
    void* p=nullptr;
    Owner()=default;
    Owner(const Owner&)=delete;
    Owner& operator=(const Owner&)=delete;
    bool close() noexcept {
        if(!p) return true;
        void* old=p; p=nullptr;
        return api->release(kind,old);
    }
    ~Owner(){ (void)close(); }
};
template<class API> struct Scope {
    API& api;
    std::array<Owner<API>,12> handles;
    size_t n=0;
    explicit Scope(API& a):api(a) {}
    void* get(Kind k,size_t bytes=0) {
        require(n<handles.size() && (n || k==Stream),"handle order");
        auto& h=handles[n]; h.api=&api; h.kind=k;
        h.p=api.create(k,bytes);
        require(h.p!=nullptr,"acquire");
        ++n;
        return h.p;
    }
    bool close() noexcept {
        if(!n) return true;
        if(!api.drain(handles[0].p)) {
            while(n) handles[--n].p=nullptr;
            return false;
        }
        bool ok=true;
        while(n) if(!handles[--n].close()) ok=false;
        return ok;
    }
    ~Scope() { (void)close(); }
};
template<class API,class Body,class Publish>
bool transaction(API& api,Body body,Publish publish) noexcept {
    Scope<API> scope(api);
    bool valid=false;
    try { body(scope); valid=true; } catch(...) { valid=false; }
    const bool clean=scope.close();
    if(!valid || !clean) return false;
    try { return publish(); } catch(...) { return false; }
}
inline bool flush_close(FILE* file,const std::string& bytes) {
    if(!file) return false;
    bool ok=std::fwrite(bytes.data(),1,bytes.size(),file)==bytes.size();
    if(std::fflush(file)!=0 || std::ferror(file)) ok=false;
    if(std::fclose(file)!=0) ok=false;
    return ok;
}
inline void sentinel(const uint8_t* p,size_t n) {
    require(std::all_of(p,p+n,[](uint8_t b){return b==255;}),"guard");
}
inline Rows output(const uint8_t* raw,int m,Arm a) {
    Rows got(m*groups(a)*H);
    const size_t size=got.size()*sizeof(float);
    sentinel(raw,pad); sentinel(raw+pad+size,slice-pad-size);
    std::memcpy(got.data(),raw+pad,size);
    require(std::all_of(got.begin(),got.end(),[](float v){return std::isfinite(v);}),"missing result");
    return got;
}
struct Baseline {
    std::array<std::array<Rows,COUNT>,M+1> first;
    void compare(const Rows& got,int m,Arm a,int shift=0,bool establish=false) {
        auto& ref=first.at(m).at(a);
        require(got.size()==size_t(m*groups(a)*H) && shift>=0 && shift<copies,"row dimensions");
        if(establish) { require(ref.empty() && !shift,"baseline reset"); ref=got; return; }
        require(ref.size()==got.size(),"unbound");
        for(size_t i=0;i<got.size();i+=H) {
            require(!std::memcmp(got.data()+i,ref.data()+i+shift,(H-shift)*4) &&
                    !std::memcmp(got.data()+i+H-shift,ref.data()+i,shift*4),"stale/misordered output");
            if(shift) require(std::memcmp(ref.data()+i,ref.data()+i+shift,(H-shift)*4),"indistinct output");
        }
    }
};
struct Key { int m,trial,rotate,pos,arm; bool operator==(const Key&) const = default; };
// Williams square: five cyclic label shifts and their reverses, repeated
// with opposite locality order. Every directed predecessor occurs four times.
inline Key key(int seq) {
    constexpr int base[]={0,1,4,2,3};
    int m=1<<(seq/200), trial=(seq/10)%20, block=seq/5%2, pos=seq%5;
    int arm=(trial%5+base[trial/5%2 ? 4-pos:pos])%5;
    return {m,trial,(block+trial+trial/10)%2,pos,arm};
}
struct Sample { Key actual; double event,wall,offset; };
struct Results {
    std::vector<Sample> rows;
    std::string csv() const {
        require(rows.size()==800,"sample count");
        double sums[4][2][COUNT][2][2]={};
        std::ostringstream out;
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out<<"seq,M,trial,rotating,pos,arm,event_us,wall_us,start_us\n"<<std::setprecision(17);
        for(int i=0;i<800;++i) {
            const auto& r=rows[i]; const auto k=r.actual;
            require(k==key(i) && r.event>0 && r.wall>0 && std::isfinite(r.event+r.wall+r.offset) &&
                    r.offset>=0 && (!i || r.offset>rows[i-1].offset),"order/clock");
            auto& v=sums[i/200][k.rotate][k.arm][k.trial/10];
            v[0]+=r.event; v[1]+=r.wall;
            out<<i<<','<<k.m<<','<<k.trial<<','<<k.rotate<<','<<k.pos<<','<<k.arm<<','<<r.event<<','<<r.wall<<','<<r.offset<<'\n';
        }
        for(auto& width:sums) for(auto& mode:width) for(auto& arm:mode) for(int c:{0,1}) {
            auto a=arm[0][c], b=arm[1][c];
            require(std::isfinite(a+b) && std::max(a,b)<=1.25*std::min(a,b),"drift");
        }
        return out.str();
    }
};
} // checked
