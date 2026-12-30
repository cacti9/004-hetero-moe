#include "basalt/kernels/cpu/pool.hpp"
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>
using namespace basalt::kernels::cpu;
static void check(bool v,const char* msg){if(!v) throw std::runtime_error(msg);}
static uint32_t rng(uint32_t& s){s^=s<<13;s^=s>>17;s^=s<<5;return s;}
// Scalar dot reads the serialized 50-byte blocks and Q8_K independently of native row kernels.
// The shared, immutable GGML codebook is a format constant, not a kernel oracle.
static double dot(const uint8_t* w,const block_q8_K* a,int n){
 double sum=0; for(int b=0;b<n/256;b++,w+=50){double d=std::ldexp(1.0,-12); // fixture half scale 0x0c00
 for(int g=0;g<8;g++){unsigned h=w[34+2*g]|unsigned(w[35+2*g])<<8; double scale=d*(1+2*((h>>12)&7))*a[b].d; int bias=(h&0x8000)?-1:1;
 for(int l=0;l<4;l++){unsigned idx=w[2+4*g+l]|(((h>>(3*l))&7)<<8); uint64_t word=iq1s_grid[idx]; for(int j=0;j<8;j++){int v=int(int8_t((word>>(8*j))&255));sum+=scale*(8*v+bias)*a[b].qs[g*32+l*8+j]/8.0;}}}}
 return sum;
}
static bool close(float x,double y){return std::isfinite(x)&&std::isfinite(y)&&std::abs(x-y)<=2e-4+3e-4*std::abs(y);}
static bool guards(const std::vector<float>& x){return x.front()==123456.f && x.back()==123456.f;}
static uint64_t hash(const void* p,size_t n){auto b=static_cast<const uint8_t*>(p);uint64_t h=14695981039346656037ULL;while(n--)h=(h^*b++)*1099511628211ULL;return h;}
int main(){try{
 NativeFmt f;std::string err; check(native_fmt(19,19,5120,2304,f,err,10),"native_fmt"); check(f.bytes==6912000&&f.up_off==2304000&&f.down_off==4608000&&f.act_bytes==20*sizeof(block_q8_K),"layout"); NativeFmt bad; check(!native_fmt(-1,-1,5120,2304,bad,err),"invalid type accepted");
 constexpr int N=6; std::vector<std::vector<uint8_t>> blobs(N); std::vector<std::vector<float>> out(N), hidden(N); std::vector<ExpertJobMulti> jobs(N); std::vector<float> x(5120); uint32_t s=1234567;
 for(auto& v:x) v=(int(rng(s)%2001)-1000)/1000.f;
 std::vector<block_q8_K> act(20);native_quant_act(f,x.data(),act.data());
 for(int e=0;e<N;e++){auto& b=blobs[e];b.resize(f.bytes);for(size_t p=0;p<b.size();p+=50){b[p]=0;b[p+1]=0x0c;for(int i=2;i<50;i++)b[p+i]=uint8_t(rng(s));}out[e].assign(5122,123456.f);hidden[e].resize(2304);jobs[e].blob=b.data();jobs[e].nt=1;jobs[e].nact[0]=act.data();jobs[e].out[0]=out[e].data()+1;}
 std::vector<uint64_t> blob_hash;for(auto& b:blobs)blob_hash.push_back(hash(b.data(),b.size()));auto act_hash=hash(act.data(),act.size()*sizeof(block_q8_K));
 {ExpertPool pool(15,PoolAffinity::All);check(pool.workers()==15&&pool.active_workers()==15,"workers"); ExpertPool::AfterDown cb=[&](const ExpertJobMulti& job,int t,const float* h){check(t==0,"token");auto i=&job-jobs.data();check(i>=0&&i<N,"job identity");std::copy(h,h+2304,hidden[i].begin());};
 pool.run_split_multi_native(f,jobs.data(),N,false,&cb);
 for(int e=0;e<N;e++){check(guards(out[e]),"output guard");for(int r=0;r<5120;r++)check(std::isfinite(out[e][r+1]),"nonfinite output");
 std::vector<block_q8_K> hq(9);native_quant_h(f,hidden[e].data(),hq.data());
 for(int r: {0,1,63,511,2047,5119}){double ref=dot(blobs[e].data()+f.down_off+size_t(r)*f.d_row,hq.data(),2304);check(close(out[e][r+1],ref),"down scalar reference");}
 for(int r:{0,1,63,511,2303}){double g=dot(blobs[e].data()+size_t(r)*f.gu_row,act.data(),5120),u=dot(blobs[e].data()+f.up_off+size_t(r)*f.up_row,act.data(),5120);g=std::min(g,10.0);u=std::clamp(u,-10.0,10.0);check(close(hidden[e][r],g/(1+std::exp(-g))*u),"gate/up scalar reference");}}
 auto saved=out[0][1];check(!close(saved,saved+1.0),"output negative control");out[0][0]=0;check(!guards(out[0]),"guard negative control");out[0][0]=123456.f;
 // Reuse the same live pool and descriptors with a reduced prefix, checking stable results and untouched deleted outputs.
 auto before=out;pool.run_split_multi_native(f,jobs.data(),3,false,nullptr);for(int e=0;e<N;e++)check(out[e]==before[e],"repeat/deleted output");
 } // pool joins before any descriptor, activation, blob, or output is destroyed
 for(int e=0;e<N;e++)check(hash(blobs[e].data(),blobs[e].size())==blob_hash[e],"blob modified");check(hash(act.data(),act.size()*sizeof(block_q8_K))==act_hash,"activation modified");
 puts("PASS: 15 workers + caller; six and three jobs; scalar samples, guards, negatives, lifecycle");return 0;
 }catch(const std::exception& e){fprintf(stderr,"FAIL: %s\n",e.what());return 1;}}
