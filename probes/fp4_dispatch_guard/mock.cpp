// Host-only injection into the actual three patched helper bodies, no CUDA headers.
#include "guard.hpp"
#include <cstdio>
using cudaError_t=int;
using cudaStream_t=int;
using dim3=int;
constexpr int cudaDevAttrComputeCapabilityMajor=12, cudaDevAttrComputeCapabilityMinor=0;
constexpr int cudaLaunchAttributeProgrammaticStreamSerialization=42;
struct cudaFuncAttributes { int ptxVersion=120, binaryVersion=120; };
struct cudaLaunchAttribute { int id; struct { int programmaticStreamSerializationAllowed; } val; };
struct cudaLaunchConfig_t { int gridDim,blockDim,stream,numAttrs; size_t dynamicSmemBytes; cudaLaunchAttribute* attrs; };
int fail=0,ordinal=0,last=0,binds=0,reads=0;
int cudaGetDevice(int* d) { *d=ordinal; return fail==1; }
int cudaDeviceGetAttribute(int* a,int v,int) { *a=v; return fail==(v?2:3); }
int cudaFuncGetAttributes(cudaFuncAttributes* f,const void*) {
    ++binds;
    if(fail==5) f->binaryVersion=90;
    return fail==4;
}
int cudaGetLastError() { ++reads; return last; }
int cudaLaunchKernelEx(cudaLaunchConfig_t* cfg, void(*)()) {
    t161::need(cfg->numAttrs==1 && cfg->attrs[0].id==42 &&
               cfg->attrs[0].val.programmaticStreamSerializationAllowed==1,"dependent attribute");
    return fail==6;
}
#include "helpers.inc"
void kernel() {}
template<class F> void reject(F f) {
    try { f(); } catch(const std::runtime_error&) { return; }
    throw std::logic_error("injected failure accepted");
}
int main() {
    auto probe=[] { sm90_usable(nullptr); };
    for(fail=1;fail<=5;++fail) reject(probe);
    fail=0;ordinal=1; reject(probe); ordinal=0;
    t161::need(sm90_usable(nullptr) && sm90_usable(nullptr) && binds==3,"invalid probe cache");
    fail=1; reject(probe);
    fail=6; reject([]{ launch_dependent_smem(kernel,1,0,0); });
    fail=0; launch_dependent_smem(kernel,1,0,0);
    t161::need(reads==0,"consumed CUDA last error");
    last=1; reject([]{ check("grouped"); }); last=0; check("grouped");
    std::puts("CPU helper injection PASS (9 rejected)");
}
