#include "victim.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <numeric>
#include <random>
#include <tuple>

int main(){
    std::mt19937 gen(313);
    std::array<int,384> ix;
    std::iota(ix.begin(),ix.end(),0);
    int empty=0,protected_count=0;
    for(int test=0;test<10000;++test){
        std::shuffle(ix.begin(),ix.end(),gen);
        int32_t ram[384],gpu[384];uint64_t stamp[384];
        int ids[6],start=1320+24*(test%40);
        std::fill_n(ram,384,-1);std::fill_n(gpu,384,-1);
        for(int i=0;i<384;++i){
            int e=ix[i];stamp[e]=test%2 ? gen()%8 : 0;
            if(i<33)gpu[e]=(test%40)*33+i;
            if(i>=33 && i<57)gpu[e]=start+i-33;
            if(i>=57 && i<218)ram[e]=i-33;
            if(i>=33 && i<33+(test%25))ram[e]=i-33;
        }
        for(int j=0;j<6;++j)ids[j]=test%3==0 ? ix[33+j] : gen()%384;
        int expected=-1;
        for(int r=33;r<33+test%25;++r){
            int e=ix[r];
            if(std::find(ids,ids+6,e)!=ids+6){++protected_count;continue;}
            if(expected<0 || std::tie(stamp[e],e)<std::tie(stamp[expected],expected))expected=e;
        }
        int got=lab313::duplicate(ram,gpu,stamp,ids,6,start);
        assert(got==expected);empty+=got<0;
        assert(lab313::duplicate(ram,gpu,stamp,ids,6,start+24)==-1);
    }
    assert(empty>400 && protected_count>1000);
    std::printf("PASS 10000 empty=%d protected=%d\n",empty,protected_count);
}
