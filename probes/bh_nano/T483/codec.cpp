#include "bh_gsq_quant.h"
#include <cassert>
#include <cmath>
#include <cstring>
#include <algorithm>
using namespace bh_gsq;
extern "C" void convert(const uint8_t* src,uint8_t* slot,float* mx,float* gsq){
    constexpr int n=768*4096;
    for(int side=0;side<2;++side){
        int k=side?4096:768;
        int used[8]={};
        std::vector<float> tmp(16*k);
        for(int t=0;t<(side?48:120);++t){
            int first=side?t:2*t+std::min(t,16);
            for(int s=first;s<first+(side?1:2+(t<16));++s){
                int offset=side*n+s*16*k;
                const uint8_t* p=src+offset/32*17;
                for(int i=0;i<16*k;i+=32,p+=17){
                    constexpr float lut[]={0,.5,1,1.5,2,3,4,6,-0.,-.5,-1,-1.5,-2,-3,-4,-6};
                    assert(*p<255);
                    float scale=std::ldexp(1.f,int(*p)-127);
                    for(int j=0;j<16;++j){
                        tmp[i+j]=scale*lut[p[1+j]&15];
                        tmp[i+16+j]=scale*lut[p[1+j]>>4];
                    }
                }
                auto b=pack_strip_bfp4(tmp.data(),k,true);
                int ch=t%8;
                auto* dst=slot+ch*442368+side*221184+used[ch];
                used[ch]+=b.size(); assert(used[ch]<=221184);
                memcpy(dst,b.data(),b.size());
                if(mx){
                    memcpy(mx+offset,tmp.data(),16*k*sizeof(float));
                    unpack_strip(dst,BH_FMT_BFP4,k,gsq+offset);
                }
            }
        }
        for(int len:used) assert(len==221184);
    }
}
