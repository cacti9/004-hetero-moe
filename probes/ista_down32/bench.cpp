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
#include "down32.hpp"
#include <cstdlib>
int main(){
 constexpr int n=2304, rows=5120, rb=450, copies=40; std::mt19937 rng(254); std::vector<uint8_t> w(size_t(rows)*rb*copies); std::vector<float> h(n),out(rows); std::vector<Q> q(72); down32::Packed p{}; std::vector<block_q8_K> stock(9);
 for(size_t off=0;off<w.size();off+=50){auto z=w.data()+off; _Float16 d=(_Float16)((1+rng()%31)/32.f); memcpy(z,&d,2); for(int g=0;g<8;g++){uint16_t v=rng(); memcpy(z+34+2*g,&v,2); for(int j=0;j<4;j++)z[2+4*g+j]=rng();}}
 for(int i=0;i<n;i++)h[i]=(int(rng()%20001)-10000)*(.00001f*(1+i/32));
 if(!down32::pack(p,h.data())) return 1;
 for(int k=0;k<72;k++){float m=0;for(int j=0;j<32;j++)m=std::max(m,std::fabs(h[32*k+j]));float inv=127.f/m;float d=1.f/inv;if(p.scales[k]!=d)return 10;int sum=0;for(int j=0;j<32;j++){int code=int(std::nearbyint(h[32*k+j]*inv));if(code!=p.codes[32*k+j])return 11;sum+=code;}if(sum!=p.sums[k])return 12;q[k].d=d;memcpy(q[k].v,p.codes+32*k,32);}
 puts("PASS quantizer reference codes scales sums");
 double maxerr=0,maxrel=0; for(int r=0;r<rows;r++){float a=scalar(w.data()+r*rb,q.data(),n),b=down32::dot(w.data()+r*rb,p); double e=fabs(double(a)-b); maxerr=std::max(maxerr,e);maxrel=std::max(maxrel,e/(1+fabs(a)));if(e>0.002*(1+fabs(a))){printf("FAIL row %d scalar %.9g new %.9g\n",r,a,b);return 1;}}
 printf("PASS independent scales 5120 rows max_abs %.9g max_normalized %.9g\n",maxerr,maxrel);
 std::fill(h.begin(),h.end(),0); if(!down32::pack(p,h.data())||down32::dot(w.data(),p)!=0) return 2; h[0]=INFINITY;if(down32::pack(p,h.data()))return 3; h[0]=NAN;if(down32::pack(p,h.data()))return 4; h[0]=std::numeric_limits<float>::denorm_min();if(down32::pack(p,h.data()))return 5;
 std::fill(h.begin(),h.end(),0);h[0]=127; h[1]=.5;h[2]=1.5;h[3]=-.5;h[4]=-1.5; if(!down32::pack(p,h.data())||p.codes[1]!=0||p.codes[2]!=2||p.codes[3]!=0||p.codes[4]!=-2) return 6;
 for(int i=0;i<n;i++)h[i]=(i%2? -1.f:1.f)*(.1f+(i%32)*.01f); if(!down32::pack(p,h.data())) return 7;for(int k=0;k<72;k++){q[k].d=p.scales[k];memcpy(q[k].v,p.codes+32*k,32);} for(int r=0;r<100;r++){float a=scalar(w.data()+r*rb,q.data(),n),b=down32::dot(w.data()+r*rb,p);if(fabs(a-b)>.002*(1+fabs(a)))return 8;} puts("PASS zero nonfinite underflow tie cancellation");
 volatile float sink=0; const void* acts[]={stock.data()};float* outs[]={out.data()};
 for(int rotating=0;rotating<2;rotating++) for(int rep=0;rep<40;rep++) for(int pos=0;pos<4;pos++){int mode=(rep%2==0 ? (pos==1||pos==2) : (pos==0||pos==3)); auto t=std::chrono::steady_clock::now(); auto base=w.data()+size_t(rotating?(rep%copies):0)*rows*rb;
 if(mode){if(!down32::pack(p,h.data()))return 9;for(int r=0;r<rows;r++)out[r]=down32::dot(base+r*rb,p);}else{basalt::kernels::cpu::quantize_q8_K_avx512(h.data(),stock.data(),n); basalt::kernels::cpu::iq1s_512_rows(base,rb,n,acts,1,outs,0,rows);} auto e=std::chrono::steady_clock::now();sink+=out[(rep*4+pos)%rows];printf("%s %s rep=%d pos=%d ms=%.6f\n",rotating?"rotate":"hot",mode?"new":"stock",rep,pos,std::chrono::duration<double,std::milli>(e-t).count()); }
 printf("sink %g bytes %zu\n",sink,w.size());
}
