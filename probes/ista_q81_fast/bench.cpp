// CPU-only injected Q8_1 witness; compile with -ffp-contract=off.
#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"
#include <immintrin.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

struct Q { float d; int8_t v[32]; uint16_t raw_sum; };
static float weight(const uint8_t *b) { _Float16 x; memcpy(&x,b,2); return float(x); }
static uint16_t header(const uint8_t *b,int g) { uint16_t x; memcpy(&x,b+34+2*g,2); return x; }
static float scalar(const uint8_t *row,const Q *q,int n) {
 float lane[32]={};
 for(int k=0;k<n/32;k++) { auto b=row+50*(k/8); auto h=header(b,k%8); int sum=0;
  for(int p=0;p<4;p++) { unsigned id=b[2+4*(k%8)+p] | (((h>>(3*p))&7)<<8); auto grid=(const int8_t*)&iq1s_grid[id];
   for(int j=0;j<8;j++) sum+=(8*grid[j]+((h&0x8000)?-1:1))*q[k].v[8*p+j]; }
  float d=weight(b)*(1+((h>>11)&14))*q[k].d;
  lane[k%32]=std::fma(d,sum*.125f,lane[k%32]);
 }
 for(int o=16;o;o>>=1) for(int i=0;i<o;i++) lane[i]+=lane[i+o];
 return lane[0];
}
#include "basalt/kernels/cpu/iq_avx512.hpp"
#include <chrono>
#include <cstdlib>
static uint32_t load32(const void *p){uint32_t x; memcpy(&x,p,4);return x;}
static float fast(const uint8_t *row,const Q *q,int n,const int *sums) {
 __m256 accum[4]={_mm256_setzero_ps(),_mm256_setzero_ps(),_mm256_setzero_ps(),_mm256_setzero_ps()};
 for(int block=0;block<n/256;block++) {
  const uint8_t *b=row+50*block; int dot[8]; float scales[8];
  for(int j=0;j<4;j++) {
   uint16_t h0=header(b,2*j),h1=header(b,2*j+1);
   uint64_t i0=_pdep_u64(load32(b+2+8*j),0x00ff00ff00ff00ffULL)|_pdep_u64(h0,0x0700070007000700ULL);
   uint64_t i1=_pdep_u64(load32(b+6+8*j),0x00ff00ff00ff00ffULL)|_pdep_u64(h1,0x0700070007000700ULL);
   auto g=_mm512_set_epi64(iq1s_grid[i1>>48],iq1s_grid[(i1>>32)&65535],iq1s_grid[(i1>>16)&65535],iq1s_grid[i1&65535],iq1s_grid[i0>>48],iq1s_grid[(i0>>32)&65535],iq1s_grid[(i0>>16)&65535],iq1s_grid[i0&65535]);
   g=_mm512_add_epi8(g,_mm512_set1_epi8(1));
   auto y=_mm512_inserti64x4(_mm512_castsi256_si512(_mm256_loadu_si256((const __m256i*)q[8*block+2*j].v)),_mm256_loadu_si256((const __m256i*)q[8*block+2*j+1].v),1);
   auto v=_mm512_dpbusd_epi32(_mm512_setzero_si512(),g,y); alignas(64) int a[16]; _mm512_store_si512(a,v);
   for(int t=0;t<2;t++) {int z=0; for(int x=0;x<8;x++) z+=a[t*8+x]; int k=8*block+2*j+t; int sum=sums[k]; uint16_t h=t?h1:h0; dot[2*j+t]=8*(z-sum)+((h&0x8000)?-sum:sum); scales[2*j+t]=weight(b)*(1+((h>>11)&14))*q[k].d; }
  }
  __m256 d=_mm256_loadu_ps(scales); __m256 x=_mm256_mul_ps(_mm256_cvtepi32_ps(_mm256_loadu_si256((const __m256i*)dot)),_mm256_set1_ps(.125f));
  int lane=block%4; accum[lane]=_mm256_fmadd_ps(d,x,accum[lane]);
 }
 alignas(32) float lanes[32]; for(int i=0;i<4;i++) _mm256_store_ps(lanes+8*i,accum[i]);
 for(int o=16;o;o>>=1) for(int i=0;i<o;i++) lanes[i]+=lanes[i+o]; return lanes[0];
}
int main(){
 constexpr int n=2304, rows=5120, rb=n/256*50; std::mt19937 rng(247); std::vector<uint8_t> w(rows*rb); std::vector<Q> q(n/32); std::vector<int> sums(n/32); std::vector<block_q8_K> stock(n/256);
 for(int r=0;r<rows;r++) for(int b=0;b<n/256;b++){auto p=w.data()+r*rb+50*b; _Float16 d=(_Float16)((1+rng()%31)/32.f); memcpy(p,&d,2); for(int g=0;g<8;g++){uint16_t h=rng(); memcpy(p+34+2*g,&h,2); for(int j=0;j<4;j++)p[2+4*g+j]=rng();}}
 for(int k=0;k<n/32;k++){q[k].d=float((_Float16)((1+rng()%127)/128.f)); q[k].raw_sum=rng(); for(int j=0;j<32;j++){q[k].v[j]=int(rng()%255)-127; sums[k]+=q[k].v[j];}}
 // Matched activation codes; Q8_K has one scale per 256 rather than eight.
 for(int b=0;b<n/256;b++){ stock[b].d=q[8*b].d; for(int g=0;g<8;g++){q[8*b+g].d=stock[b].d; for(int j=0;j<32;j++) stock[b].qs[32*g+j]=q[8*b+g].v[j]; for(int h=0;h<2;h++){int z=0;for(int j=0;j<16;j++)z+=q[8*b+g].v[16*h+j];stock[b].bsums[2*g+h]=z;}}}
 for(int r=0;r<rows;r++){float a=scalar(w.data()+r*rb,q.data(),n),b=fast(w.data()+r*rb,q.data(),n,sums.data());if(memcmp(&a,&b,4)){printf("FAIL row=%d %.9g %.9g\n",r,a,b);return 1;}}
 puts("PASS scalar bitwise 5120 rows K=2304");
 std::vector<float> out(rows); const void *act[]={stock.data()}; float *outs[]={out.data()}; volatile float sink=0;
 for(int mode=0;mode<2;mode++){for(int rep=-2;rep<10;rep++){auto t=std::chrono::steady_clock::now();if(mode==0)for(int r=0;r<rows;r++)out[r]=fast(w.data()+r*rb,q.data(),n,sums.data()); else basalt::kernels::cpu::iq1s_512_rows(w.data(),rb,n,act,1,outs,0,rows);auto e=std::chrono::steady_clock::now();sink+=out[rep<0?0:rep]; if(rep>=0)printf("%s rep=%d ms=%.6f\n",mode?"stock":"fast",rep,std::chrono::duration<double,std::milli>(e-t).count());}}
 printf("sink %g\n",sink);
}
