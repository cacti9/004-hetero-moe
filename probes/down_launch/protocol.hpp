#pragma once
#include <array>
#include <cstdint>
#include <stdexcept>
#include <string_view>

namespace timing {
constexpr std::array names{"waves","reuse"};
constexpr unsigned samples=200,warmups=10;
struct Results {
    std::array<int64_t,2> first{};
    std::array<std::array<int64_t,samples>,2> ns{};
};
// Both check passes and all warmups use exactly the timed path. The last
// measured pair doubles as the postflight snapshot, never a replacement sample.
template<class Backend,class Clock> Results run(Backend& b,Clock clock) {
    Results r;
    auto pair=[&](unsigned i,std::string_view phase,auto record){
        for(unsigned a:{i%2,1-i%2}) {
            b.poison(a,phase);
            auto start=clock();
            b.enqueue(a,0);
            if(!a)b.enqueue(a,1);
            b.finish();
            auto end=clock();
            if(end<=start)throw std::runtime_error("invalid clock interval");
            b.validate(a,phase);
            record(a,end-start);
        }
    };
    pair(0,"pre",[&](unsigned a,int64_t ns){r.first[a]=ns;});
    pair(1,"reverse",[](unsigned,int64_t){});
    for(unsigned i=0;i<warmups;++i)pair(i,"",[](unsigned,int64_t){});
    for(unsigned i=0;i<samples;++i)pair(i,i+1==samples?"post":"",[&](unsigned a,int64_t ns){r.ns[a][i]=ns;});
    return r;
}
} // namespace timing
