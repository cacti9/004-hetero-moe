#include "guard.hpp"
#include "basalt/kernels/iq_kernels.hpp"
#include <cstdio>
using namespace t161;
int negatives=0;
template<class F> void reject(F f) {
    try { f(); } catch (const std::runtime_error&) { ++negatives; return; }
    throw std::logic_error("accepted negative fixture");
}
int main() {
    checked(0,"ok");
    for (auto name : {"cudaGetDevice", "CC major", "CC minor", "cudaFuncGetAttributes", "cudaLaunchKernelEx", "cudaGetLastError"})
        reject([&]{ checked(1,name); });
    image(12,0,120,120);
    reject([]{ image(9,0,120,120); });
    reject([]{ image(12,1,120,120); });
    reject([]{ image(12,0,0,120); });
    reject([]{ image(12,0,120,90); });
    defaults(false,false,2,0,true);
    for(int i=0;i<5;++i) reject([&]{ defaults(i==0,i==1,i==2?1:2,i==3,i!=4); });
    State s;
    for(int t : {19,39}) {
        basalt::kernels::NativeExpertLayout l;
        l.gu_type=l.up_type=l.d_type=t;
        l.n_embd=5120; l.n_ff=2304;
        l.gu_row=l.up_row=t==19?1000:2720;
        l.d_row=t==19?450:1224;
        l.up_off=l.gu_row*2304; l.down_off=2*l.up_off; l.bytes=3*l.up_off;
        for(int m:{1,2,4,8}) for(int n:{1,3,4}) {
            if(t==39 && n!=1) { reject([&]{shape(l,10,n,n*m,0);}); continue; }
            shape(l,10,n,n*m,0);
            s.begin(t); s.gu(t); s.clamp(); s.down(t); s.finish();
        }
        reject([&]{shape(l,10,1,3,0);});
        reject([&]{shape(l,10,1,1,1);});
        reject([&]{shape(l,0,1,1,0);});
        ++l.down_off; reject([&]{shape(l,10,1,1,0);}); --l.down_off;
        l.d_type=40; reject([&]{shape(l,10,1,1,0);});
    }
    need(s.read().iq19==12 && s.read().mx39==4,"wrong counts");
    reject([&]{s.begin(40);});
    s.begin(19);
    reject([&]{s.begin(19);}); reject([&]{s.read();}); reject([&]{s.gu(39);}); reject([&]{s.clamp();});
    s.gu(19); reject([&]{s.down(19);}); s.clamp(); reject([&]{s.down(39);}); reject([&]{s.finish();});
    std::printf("CPU dispatch contract PASS (16 valid, %d rejected)\n",negatives);
}
