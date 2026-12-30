#pragma once
// IQ1_S K=2304, 32-value independently scaled symmetric activations.
// Requires iq1s_grid in scope, AVX512F/BW/DQ/VL/VNNI, BMI2, FMA and F16C.
#include <immintrin.h>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
namespace down32 {
struct Packed { alignas(64) int8_t codes[2304]; float scales[72]; int sums[72]; };
inline bool pack(Packed& p, const float* h) {
 for(int k=0;k<72;k++) {
  float m=0; for(int j=0;j<32;j++){float x=h[k*32+j]; if(!std::isfinite(x)) return false; m=std::fmax(m,std::fabs(x));}
  if(!m){p.scales[k]=0;p.sums[k]=0;std::memset(p.codes+32*k,0,32);continue;}
  float inv=127.f/m; if(!std::isfinite(inv) || inv==0) return false;
  p.scales[k]=1.f/inv; int sum=0;
  for(int j=0;j<32;j++){float x=std::nearbyint(h[k*32+j]*inv); if(!std::isfinite(x)||x < -127 || x > 127) return false; int v=(int)x; p.codes[k*32+j]=v; sum+=v;} p.sums[k]=sum;
 }
 return true;
}
inline float dot(const uint8_t* row,const Packed& p) {
 __m512 acc=_mm512_setzero_ps();
 for(int b=0;b<9;b++) {const uint8_t* w=row+50*b; _Float16 hd; std::memcpy(&hd,w,2); float d=(float)hd;
  for(int j=0;j<4;j++) {uint16_t h0,h1;uint32_t l0,l1;std::memcpy(&h0,w+34+4*j,2);std::memcpy(&h1,w+36+4*j,2);std::memcpy(&l0,w+2+8*j,4);std::memcpy(&l1,w+6+8*j,4);
   uint64_t i0=_pdep_u64(l0,0x00ff00ff00ff00ffULL)|_pdep_u64(h0,0x0700070007000700ULL),i1=_pdep_u64(l1,0x00ff00ff00ff00ffULL)|_pdep_u64(h1,0x0700070007000700ULL);
   __m512i g=_mm512_set_epi64(iq1s_grid[i1>>48],iq1s_grid[(i1>>32)&65535],iq1s_grid[(i1>>16)&65535],iq1s_grid[i1&65535],iq1s_grid[i0>>48],iq1s_grid[(i0>>32)&65535],iq1s_grid[(i0>>16)&65535],iq1s_grid[i0&65535]);
   g=_mm512_add_epi8(g,_mm512_set1_epi8(1));
   __m512i q=_mm512_loadu_si512(p.codes+256*b+64*j);
   __m512i v=_mm512_dpbusd_epi32(_mm512_setzero_si512(),g,q);
   // g=grid+1; correction converts 8*g to 8*grid+delta.
   int k=8*b+2*j; int c0=(((h0&0x8000)?-1:1)-8)*p.sums[k], c1=(((h1&0x8000)?-1:1)-8)*p.sums[k+1];
   v=_mm512_slli_epi32(v,3); v=_mm512_add_epi32(v,_mm512_set_epi32(0,0,0,0,0,0,0,c1,0,0,0,0,0,0,0,c0));
   float s0=d*(1+((h0>>11)&14))*p.scales[k]*.125f, s1=d*(1+((h1>>11)&14))*p.scales[k+1]*.125f;
   __m512 s=_mm512_mask_blend_ps(0xff00,_mm512_set1_ps(s0),_mm512_set1_ps(s1)); acc=_mm512_fmadd_ps(_mm512_cvtepi32_ps(v),s,acc);
  }
 }
 return _mm512_reduce_add_ps(acc);
}
}
