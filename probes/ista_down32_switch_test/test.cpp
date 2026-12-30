#define GGML_COMMON_DECL_CPP
#define GGML_COMMON_IMPL_CPP
#include "basalt/ggml/ggml_common.h"
#include "basalt/kernels/cpu/iq_avx512.hpp"
#include "impl.hpp"
#include <vector>
#include <thread>
#include <chrono>
#include <string>
#include <cstdio>
#include <cstdlib>
#include <limits>
using namespace lab259;
int main(int argc,char**argv) {
 std::string c=argc>1?argv[1]:"positive";
 Fmt f; f.gu_type=f.up_type=f.d_type=19; f.gu_act=f.d_act=15; f.n_embd=5120; f.n_ff=f.n_ffk=2304; f.gu_row=f.up_row=1000; f.d_row=450; f.up_off=2304000; f.down_off=4608000; f.bytes=6912000; f.act_bytes=5840; f.h_bytes=2628; f.swiglu_limit=10;
 std::vector<uint8_t> blob(f.bytes); for(size_t o=f.down_off;o<blob.size();o+=50) { _Float16 d=.125; memcpy(blob.data()+o,&d,2); for(int i=2;i<50;i++) blob[o+i]=(o+i)*37; }
 std::vector<float> h(2304), y(5120,-999), expected(5120); for(int i=0;i<2304;i++)h[i]=(i%41-20)*.01f;
 auto yes=[](){return true;}; auto no=[](){return false;};
 if(c=="geometry")f.n_ff=1;
 if(c=="fp")_mm_setcsr((_mm_getcsr()&~0x6000u)|0x2000u);
 if(c=="bypass") { f.d_type=18; prepared(f,1,h.data()); if(range(f,1,blob.data(),h.data(),y.data(),0,5120,yes))return 1; f.d_type=19; if(range(f,2,blob.data(),h.data(),y.data(),0,5120,yes))return 2; return 0; }
 prepared(f,1,h.data());
 if(c=="duplicate") {prepared(f,1,h.data()); return 1;}
 if(c=="missing") {std::vector<float> h2(2304); range(f,1,blob.data(),h2.data(),y.data(),0,1,yes);return 1;}
 if(c=="isa") {range(f,1,blob.data(),h.data(),y.data(),0,1,no);return 1;}
 if(c=="bounds") {range(f,1,blob.data(),h.data(),y.data(),-1,1,yes);return 1;}
 if(c=="null") {range(f,1,nullptr,h.data(),y.data(),0,1,yes);return 1;}
 if(c=="pack") {h[0]=std::numeric_limits<float>::infinity(); range(f,1,blob.data(),h.data(),y.data(),0,1,yes);return 1;}
 if(c=="overlap") {range(f,1,blob.data(),h.data(),y.data(),0,2,yes);range(f,1,blob.data(),h.data(),y.data(),1,3,yes);return 1;}
 if(c=="partial") {range(f,1,blob.data(),h.data(),y.data(),0,1,yes);return 0;}
 if(c=="empty") {if(range(f,1,blob.data(),h.data(),y.data(),4,4,yes))return 1;return 0;}
 bool treatment=state().mode==Mode::treatment;
 if(treatment) {down32::Packed p; if(!down32::pack(p,h.data()))return 3; for(int r=0;r<5120;r++)expected[r]=down32::dot(blob.data()+f.down_off+450*r,p);}
 else { std::vector<block_q8_K> q(9); basalt::kernels::cpu::quantize_q8_K_avx512(h.data(),q.data(),2304); const void* a[]={q.data()}; float* out[]={expected.data()}; basalt::kernels::cpu::iq1s_512_rows(blob.data()+f.down_off,450,2304,a,1,out,0,5120); }
 std::vector<block_q8_K> q(9); basalt::kernels::cpu::quantize_q8_K_avx512(h.data(),q.data(),2304); const void* a[]={q.data()}; float* out[]={y.data()};
 auto work=[&](int lo,int hi){std::this_thread::sleep_for(std::chrono::milliseconds(lo?1:3)); bool changed=range(f,1,blob.data(),h.data(),y.data(),lo,hi,yes); if(changed!=treatment)std::_Exit(40); if(!changed)basalt::kernels::cpu::iq1s_512_rows(blob.data()+f.down_off,450,2304,a,1,out,lo,hi);};
 if(c=="ordinary")work(0,5120); else if(c=="disjoint") {work(1000,2000); for(int i=0;i<5120;i++) if((i<1000||i>=2000) && y[i]!=-999) return 5; work(0,1000); work(2000,5120);} else {std::thread t(work,0,1700),u(work,1700,5120);t.join();u.join();}
 for(int i=0;i<5120;i++)if(y[i]!=expected[i]) {fprintf(stderr,"mismatch %d\n",i); return 4;} puts("PASS exact output");
}
