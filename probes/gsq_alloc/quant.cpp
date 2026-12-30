#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <omp.h>
extern "C" uint64_t quant(const float* a, float* b, float* c, int n, int k) {
 uint64_t changed=0;
 #pragma omp parallel for reduction(+:changed) schedule(static)
 for(int t=0;t<k*(n/16);++t) {
  int col=t/(n/16), row=(t%(n/16))*16;
  float v[16], peak=0;
  for(int j=0;j<16;j++) {v[j]=a[(row+j)*k+col]; peak=std::max(peak,std::abs(v[j]));}
  if(peak==0) {for(int j=0;j<16;j++) b[(row+j)*k+col]=c[(row+j)*k+col]=0; continue;}
  int e; std::frexp(peak,&e); --e;
  double best=std::numeric_limits<double>::infinity(); int be=0;
  for(int shift=-2;shift<=1;shift++) {
   float step=std::ldexp(1.0f,e+shift-2); double cost=0;
   for(int j=0;j<16;j++){float q=std::min(7.0f,std::nearbyint(std::abs(v[j])/step)); double d=double(std::abs(v[j]))-double(q*step);cost+=d*d;}
   if(cost<best){best=cost;be=e+shift;}
  }
  float step=std::ldexp(1.0f,be-2), step8=std::ldexp(1.0f,e-6);
  for(int j=0;j<16;j++){
   float sign=std::signbit(v[j])?-1.0f:1.0f;
   float q=std::min(7.0f,std::nearbyint(std::abs(v[j])/step));
   float q8=std::min(127.0f,std::nearbyint(std::abs(v[j])/step8));
   int pos=(row+j)*k+col; b[pos]=q?sign*q*step:0; c[pos]=q8?sign*q8*step8:0;
   changed+=(c[pos]!=v[j]);
  }
 }
 return changed;
}
