#include "bh_gsq_quant.h"
#include <cstdint>
extern "C" int fidelity_quant(const float* in, float* out, int n, int k, int fmt, int opt) {
 if(n%16 || k%64) return -1;
 #pragma omp parallel for schedule(dynamic)
 for(int i=0;i<n;i+=16) {
  const float* p=in+(size_t)i*k;
  auto b=fmt==BH_FMT_BFP4 ? bh_gsq::pack_strip_bfp4(p,k,opt) : fmt==BH_FMT_BFP2 ? bh_gsq::pack_strip_bfp2(p,k,opt) : bh_gsq::pack_strip_tq1_75(p,k,opt);
  bh_gsq::unpack_strip(b.data(),fmt,k,out+(size_t)i*k);
 }
 return 0;
}
