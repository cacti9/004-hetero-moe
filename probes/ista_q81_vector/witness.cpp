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
static float vector_dot(const uint8_t *row,const Q *q,int n) {
 float lane[32]={}; const __m512i ones=_mm512_set1_epi8(1), pairs=_mm512_set1_epi16(1);
 for(int k=0;k<n/32;k++) { auto b=row+50*(k/8); auto h=header(b,k%8);
  alignas(64) uint8_t grid[64]={}; alignas(64) int8_t codes[64]={};
  for(int p=0;p<4;p++) { unsigned id=b[2+4*(k%8)+p] | (((h>>(3*p))&7)<<8); auto g=(const int8_t*)&iq1s_grid[id]; for(int j=0;j<8;j++) grid[8*p+j]=g[j]+1; }
  memcpy(codes,q[k].v,32);
  __m512i v=_mm512_load_si512(grid), x=_mm512_load_si512(codes);
  __m512i a=_mm512_madd_epi16(_mm512_maddubs_epi16(v,x),pairs);
  __m512i c=_mm512_madd_epi16(_mm512_maddubs_epi16(ones,x),pairs);
  int code_sum=_mm512_reduce_add_epi32(c);
  int dot8=8*(_mm512_reduce_add_epi32(a)-code_sum)+((h&0x8000)?-code_sum:code_sum);
  float d=weight(b)*(1+((h>>11)&14))*q[k].d;
  lane[k%32]=std::fma(d,dot8*.125f,lane[k%32]);
 }
 for(int o=16;o;o>>=1) for(int i=0;i<o;i++) lane[i]+=lane[i+o];
 return lane[0];
}
static bool same(float a,float b) { return memcmp(&a,&b,4)==0; }
int main() {
 std::mt19937 rng(247); unsigned seen[2048]={}; int cases=0;
 for(int n: {256,512,2304,5120}) for(int trial=0;trial<128;trial++) {
  std::vector<uint8_t> row(n/256*50); std::vector<Q> q(n/32);
  for(int block=0;block<n/256;block++) { auto b=row.data()+50*block; _Float16 dw=(_Float16)((int(rng()%31)+1)/32.f); memcpy(b,&dw,2);
   for(int g=0;g<8;g++) { uint16_t h=((trial+g+block)&7)<<12 | (((trial+g)&1)<<15);
    for(int p=0;p<4;p++) { unsigned id=(cases*4+g*4+p+block*32)%2048; seen[id]++; b[2+4*g+p]=id&255; h|=(id>>8)<<(3*p); }
    memcpy(b+34+2*g,&h,2); auto &z=q[8*block+g]; z.d=float((_Float16)((1+(rng()%127))/128.f)); z.raw_sum=uint16_t(rng());
    for(int j=0;j<32;j++) z.v[j]=trial%4==0 ? (j%2 ? -127 : 127) : int(rng()%255)-127;
   }
  }
  float a=scalar(row.data(),q.data(),n), b=vector_dot(row.data(),q.data(),n);
  if(!same(a,b)) { printf("FAIL n=%d trial=%d %.9g %.9g\n",n,trial,a,b); return 1; }
  for(auto &x:q) x.raw_sum^=0xffff;
  if(!same(b,vector_dot(row.data(),q.data(),n))) return 2;
  cases++;
 }
 int count=0; for(auto x:seen) count+=x!=0; printf("PASS cases=%d grid=%d/2048 lengths=256,512,2304,5120 raw-sum poison invariant\n",cases,count); return count!=2048;
}
