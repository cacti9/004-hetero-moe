#pragma once
#include <cstdint>

namespace lab313 {
// Main homes never have an occupied RAM slot. Only extension copies may be redundant.
// Ignore unoccupied RAM indices, protect every busy ID, prefer oldest then lowest ID.
inline int duplicate(const int32_t* ram, const int32_t* gpu, const uint64_t* stamp,
                     const int* busy, int k, int extension) {
    int best=-1;
    for(int e=0;e<384;++e){
        if(ram[e]<0 || gpu[e]<extension || gpu[e]>=extension+24) continue;
        bool protected_id=false;
        for(int i=0;i<k;++i) protected_id |= busy[i]==e;
        if(!protected_id && (best<0 || stamp[e]<stamp[best])) best=e;
    }
    return best;
}
}
