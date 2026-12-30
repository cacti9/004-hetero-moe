#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"
#include "down32.hpp"
#include <sys/mman.h>
#include <unistd.h>
#include <cfenv>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstring>
#include <limits>

static void fail(const char* s,int i=0){printf("FAIL %s %d\n",s,i);exit(1);}
static long double oracle(const uint8_t* r,const down32::Packed& p,long double& magnitude){
 long double out=0; magnitude=0;
 for(int k=0;k<72;k++){const uint8_t* b=r+50*(k/8); int g=k%8; uint16_t h; _Float16 hd; memcpy(&h,b+34+2*g,2);memcpy(&hd,b,2);
  int sum=0; for(int t=0;t<4;t++){int id=b[2+4*g+t]+(((h>>(3*t))&7)<<8); uint64_t grid=iq1s_grid[id]; for(int j=0;j<8;j++){int x=int((grid>>(8*j))&255); if(x>=128)x-=256;sum+=(8*x+((h&0x8000)?-1:1))*int(p.codes[32*k+8*t+j]);}}
  long double v=(long double)(float)hd*(1+((h>>11)&14))*(long double)p.scales[k]*sum/8;out+=v;magnitude+=fabsl(v);
 }return out;
}
int main(){
 printf("mxcsr=0x%04x rounding=%d page=%ld\n",_mm_getcsr(),fegetround(),sysconf(_SC_PAGESIZE));
 if(fegetround()!=FE_TONEAREST || (_mm_getcsr() & ((1<<15)|(1<<6)))) fail("unexpected FP environment");
 size_t pg=sysconf(_SC_PAGESIZE);auto mem=(uint8_t*)mmap(nullptr,2*pg,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);if(mem==MAP_FAILED||mprotect(mem+pg,pg,PROT_NONE))fail("guard setup");uint8_t* row=mem+pg-450;
 down32::Packed p{}; float a[2304]{};std::mt19937 rng(260);
 if(!down32::pack(p,a))fail("zeros");for(int k=0;k<72;k++)if(p.scales[k]!=0||p.sums[k]!=0)fail("zero pack",k);
 a[0]=127;a[1]=.5;a[2]=1.5;a[3]=2.5;a[4]=-.5;a[5]=-1.5;a[6]=-2.5;if(!down32::pack(p,a)||p.codes[1]!=0||p.codes[2]!=2||p.codes[3]!=2||p.codes[4]!=0||p.codes[5]!=-2||p.codes[6]!=-2)fail("ties");
 std::fill(std::begin(a),std::end(a),0.f); for(float x:{INFINITY,-INFINITY,NAN,std::numeric_limits<float>::denorm_min()}){a[0]=x;if(down32::pack(p,a))fail("invalid input");}a[0]=FLT_MAX;if(!down32::pack(p,a))fail("FLT_MAX");
 double maxabs=0,maxratio=0;int cases=0;const float scales[]={0x1p-30f,0.0001f,1.f,127.f,0x1p20f};
 for(int id=0;id<2048;id++)for(int mode=0;mode<4;mode++){
  for(int k=0;k<72;k++)for(int j=0;j<32;j++){float s=scales[(k+mode)%5]; int v=mode==0?((j&1)?-127:127):mode==1?127:mode==2?((k&1)?-127:127):int(rng()%255)-127;a[32*k+j]=s*v;}
  if(!down32::pack(p,a))fail("pack",id);
  for(int k=0;k<72;k++){float m=0;for(int j=0;j<32;j++)m=std::max(m,std::fabs(a[32*k+j]));float inv=127.f/m;float scale=1.f/inv;int sum=0;for(int j=0;j<32;j++){int q=(int)std::nearbyint(a[32*k+j]*inv);if(q!=p.codes[32*k+j])fail("code",id);sum+=q;}if(sum!=p.sums[k]||p.scales[k]!=scale)fail("sum/scale",id);}
  for(int b=0;b<9;b++){uint8_t* z=row+50*b; _Float16 d=(_Float16)((mode==2 && (b&1)?-1.f:1.f)*(1+(b%3))*.125f);memcpy(z,&d,2);for(int g=0;g<8;g++){int n=(id+g+b)%2048;uint16_t h=(uint16_t)(((n>>8)*0x249)|(((g+b+mode)&7)<<12)|(((g+b+mode)&1)<<15));memcpy(z+34+2*g,&h,2);for(int t=0;t<4;t++)z[2+4*g+t]=n&255;}}
  long double mag;long double ref=oracle(row,p,mag);float got=down32::dot(row,p);long double err=fabsl((long double)got-ref);long double bound=2e-6L*mag+1e-30L;if(!std::isfinite(got)||err>bound){printf("FAIL dot id=%d mode=%d got=%.9g ref=%.12Lg mag=%.12Lg err=%.12Lg bound=%.12Lg\n",id,mode,got,ref,mag,err,bound);return 1;}maxabs=std::max(maxabs,(double)err);maxratio=std::max(maxratio,(double)(err/(mag+1e-30L)));cases++;
 }
 printf("PASS cases=%d all 2048 grid IDs signs all 8 multipliers, guarded 450-byte final row; max_abs=%.9g max_err_over_sumabs=%.9g\n",cases,maxabs,maxratio);munmap(mem,2*pg);
}
