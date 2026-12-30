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
using namespace lab266;
int main(int argc,char**argv) {
 std::string c=argc>1?argv[1]:"positive";
 Fmt f; f.gu_type=f.up_type=f.d_type=19; f.gu_act=f.d_act=15; f.n_embd=5120; f.n_ff=f.n_ffk=2304; f.gu_row=f.up_row=1000; f.d_row=450; f.up_off=2304000; f.down_off=4608000; f.bytes=6912000; f.act_bytes=5840; f.h_bytes=2628; f.swiglu_limit=10;
 std::vector<uint8_t> blob(f.bytes); for(size_t o=f.down_off;o<blob.size();o+=50) { _Float16 d=.125; memcpy(blob.data()+o,&d,2); for(int i=2;i<50;i++) blob[o+i]=(o+i)*37; }
 std::vector<float> h(2304), y(5120,-999), expected(5120); for(int i=0;i<2304;i++)h[i]=(i%41-20)*.01f;
 auto yes=[](){return true;}; auto no=[](){return false;}; auto &s=state();
 if(c=="geometry")f.n_ff=1;
 if(c=="fp")_mm_setcsr((_mm_getcsr()&~0x6000u)|0x2000u);
 if(c=="no_pool") {s.publish();return 1;}
 s.pool(true);
 if(c=="other") {Fmt other=f;other.d_type=18;s.enumerate(other,1,h.data(),blob.data(),y.data());}
 if(c=="join") {s.publish(); return 1;}
 if(c=="wide") {s.enumerate(f,2,h.data(),blob.data(),y.data());s.pool(false);s.publish();return 1;}
 if(c=="no_expected") {s.pool(false);s.publish();return 1;}
 if(c=="bad_nt") {s.enumerate(f,0,h.data(),blob.data(),y.data());return 1;}
 if(c=="missing_prepare") {s.prepare(f,1,h.data());return 1;}
 if(c=="bypass") { Fmt other=f; other.d_type=18; s.enumerate(other,1,h.data(),blob.data(),y.data()); if(range(other,1,blob.data(),h.data(),y.data(),0,5120,yes,[]{}))return 1; if(range(f,2,blob.data(),h.data(),y.data(),0,5120,yes,[]{}))return 2; s.pool(false); if(s.mode!=Mode::disabled && s.other!=1)return 3; return 0; }
 s.enumerate(f,1,h.data(),blob.data(),y.data());
 if(c=="duplicate_enum") {s.enumerate(f,1,h.data(),blob.data(),y.data());return 1;}
 if(c=="unprepared") {s.pool(false);s.publish();return 1;}
 s.prepare(f,1,h.data());
 if(c=="duplicate") {s.prepare(f,1,h.data());return 1;}
 auto call=[&](const uint8_t* b,const float* hp,float* out,int lo,int hi,auto isa){return range(f,1,b,hp,out,lo,hi,isa,[]{});};
 if(c=="missing") {std::vector<float> h2(2304); call(blob.data(),h2.data(),y.data(),0,1,yes);return 1;}
 if(c=="isa") {call(blob.data(),h.data(),y.data(),0,1,no);return 1;}
 if(c=="bounds") {call(blob.data(),h.data(),y.data(),-1,1,yes);return 1;}
 if(c=="null") {call(nullptr,h.data(),y.data(),0,1,yes);return 1;}
 if(c=="pack") {h[0]=std::numeric_limits<float>::infinity(); call(blob.data(),h.data(),y.data(),0,1,yes);return 1;}
 if(c=="overlap") {call(blob.data(),h.data(),y.data(),0,2,yes);call(blob.data(),h.data(),y.data(),1,3,yes);return 1;}
 if(c=="partial" || c=="empty") {call(blob.data(),h.data(),y.data(),0,c=="empty"?0:1,yes);s.pool(false);s.publish();return 1;}
 bool treatment=s.mode==Mode::treatment;
 if(treatment) {down32::Packed p; if(!down32::pack(p,h.data()))return 3; for(int r=0;r<5120;r++)expected[r]=down32::dot(blob.data()+f.down_off+450*r,p);}
 else { std::vector<block_q8_K> q(9); basalt::kernels::cpu::quantize_q8_K_avx512(h.data(),q.data(),2304); const void* a[]={q.data()}; float* out[]={expected.data()}; basalt::kernels::cpu::iq1s_512_rows(blob.data()+f.down_off,450,2304,a,1,out,0,5120); }
 std::vector<block_q8_K> q(9); basalt::kernels::cpu::quantize_q8_K_avx512(h.data(),q.data(),2304); const void* a[]={q.data()}; float* out[]={y.data()};
 auto work=[&](int lo,int hi){std::this_thread::sleep_for(std::chrono::milliseconds((c=="reverse" ? !lo : !!lo)?1:4)); auto stock=[&]{basalt::kernels::cpu::iq1s_512_rows(blob.data()+f.down_off,450,2304,a,1,out,lo,hi);}; bool handled=range(f,1,blob.data(),h.data(),y.data(),lo,hi,yes,stock); if(handled!=(s.mode!=Mode::disabled))std::_Exit(40); if(!handled)stock();};
 int iterations=c=="reuse"?2:1;
 for(int it=0;it<iterations;it++) {
  if(it) {std::fill(y.begin(),y.end(),-999);s.enumerate(f,1,h.data(),blob.data(),y.data());s.prepare(f,1,h.data());}
  if(c=="ordinary")work(0,5120); else if(c=="disjoint") {work(1000,2000); for(int i=0;i<5120;i++) if((i<1000||i>=2000) && y[i]!=-999) return 5; work(0,1000); work(2000,5120);} else {std::thread t(work,0,1700),u(work,1700,5120);t.join();u.join();}
  for(int i=0;i<5120;i++)if(y[i]!=expected[i]) {fprintf(stderr,"mismatch %d\n",i); return 4;}
 }
 s.pool(false);s.publish(); if(c=="closed") s.pool(true); puts("PASS exact output");
}
