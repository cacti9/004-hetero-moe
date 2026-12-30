#include "basalt/kernels/cpu/pool.hpp"
#define GGML_COMMON_DECL_CPP
#include "basalt/ggml/ggml_common.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <vector>
#include <sched.h>
#include <unistd.h>
using namespace basalt::kernels::cpu;
using Clock=std::chrono::steady_clock;
static void ck(bool b,const char*s){if(!b)throw std::runtime_error(s);}
static uint32_t rng(uint32_t& s){s^=s<<13;s^=s>>17;s^=s<<5;return s;}
static uint64_t hash(const void*p,size_t n){auto b=(const uint8_t*)p;uint64_t h=14695981039346656037ULL;while(n--)h=(h^*b++)*1099511628211ULL;return h;}
static long long ns(Clock::time_point a,Clock::time_point b){return std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();}
int main(int argc,char**argv){try{
 ck(argc==3,"usage: timer (--test|--full) OUTPUT_ROOT (must already exist and be empty)"); bool test=std::string(argv[1])=="--test";ck(test||std::string(argv[1])=="--full","mode");std::string root=argv[2];
 cpu_set_t cpus;CPU_ZERO(&cpus);ck(sched_getaffinity(0,sizeof(cpus),&cpus)==0,"affinity");ck(CPU_COUNT(&cpus)>=16,"need at least 16 allowed CPUs");
 NativeFmt f;std::string err;ck(native_fmt(19,19,5120,2304,f,err,10),"native_fmt");ck(f.bytes==6912000&&f.up_off==2304000&&f.down_off==4608000,"layout");
 std::ofstream csv(root+"/raw.csv"),ctl(root+"/timer-control.csv"),meta(root+"/metadata.txt");ck(csv&&ctl&&meta,"output open");
 csv<<"sequence,protocol,regime,round,phase,visit,position,arm,jobs,ids,removed_slots,elapsed_ns,output_hashes\n";ctl<<"sequence,elapsed_ns\n";
 meta<<"mode="<<(test?"test":"full")<<"\nallowed_cpus=";for(int i=0;i<CPU_SETSIZE;i++)if(CPU_ISSET(i,&cpus))meta<<i<<",";meta<<"\nonline_cpus="<<sysconf(_SC_NPROCESSORS_ONLN)<<"\nblob_bytes="<<f.bytes<<"\nworkers=15 caller=1 affinity=All\n";
 for(int i=0;i<(test?16:10000);i++){auto a=Clock::now();auto b=Clock::now();ctl<<i<<","<<ns(a,b)<<"\n";}
 int count=test?6:102;std::vector<std::vector<uint8_t>> blobs(count);uint32_t s=1234567;
 for(auto& b:blobs){b.resize(f.bytes);for(size_t p=0;p<b.size();p+=50){unsigned d=0x0a00+(rng(s)%0x400);b[p]=d&255;b[p+1]=d>>8;for(int j=2;j<50;j++)b[p+j]=uint8_t(rng(s));}}
 std::vector<uint64_t> bh;for(auto&b:blobs)bh.push_back(hash(b.data(),b.size()));
 std::vector<float>x(5120);for(auto&v:x)v=(int(rng(s)%2001)-1000)/1000.f;std::vector<block_q8_K> act(20);native_quant_act(f,x.data(),act.data());auto ah=hash(act.data(),act.size()*sizeof(block_q8_K));
 std::vector<std::vector<float>> out(6,std::vector<float>(5122,123456.f));std::vector<ExpertJobMulti> jobs(6);std::vector<uint64_t> expected(count,0);std::vector<bool> seen(count,false);
 // A separate touched region exceeds the entire 96-blob working set between blocked arms.
 std::vector<uint8_t> eviction(test?4096:97*f.bytes,1);volatile uint64_t sink=0;uint64_t seq=0;
 {ExpertPool pool(15,PoolAffinity::All);ck(pool.workers()==15&&pool.active_workers()==15,"pool geometry");
 for(const auto& entry:std::filesystem::directory_iterator("/proc/self/task")){std::ifstream st(entry.path()/"status");std::string line;meta<<"task="<<entry.path().filename().string()<<"\n";while(std::getline(st,line))if(line.rfind("Cpus_allowed_list:",0)==0||line.rfind("Mems_allowed_list:",0)==0)meta<<line<<"\n";std::ifstream stat(entry.path()/"stat");if(std::getline(stat,line))meta<<"proc_task_stat="<<line<<"\n";}
 {std::ifstream cg("/proc/self/cgroup");std::string line;while(std::getline(cg,line))meta<<"cgroup="<<line<<"\n";}
 auto visit=[&](int protocol,int regime,int round,bool warm,int v,int pos,int arm){
  int ids[6];for(int j=0;j<6;j++)ids[j]=regime?(test?j:6+(v*6+j)%96):j;
  // Remove slots v%6, (v+1)%6, (v+2)%6 in nested order.
  int n=0;std::string idstr,rm;for(int j=0;j<6;j++){bool remove=false;for(int k=0;k<arm;k++)if(j==(v+k)%6)remove=true;if(remove){if(!rm.empty())rm+=':';rm+=std::to_string(j);continue;}
   if(!idstr.empty())idstr+=':';idstr+=std::to_string(ids[j]);jobs[n]=ExpertJobMulti{};jobs[n].blob=blobs[ids[j]].data();jobs[n].nt=1;jobs[n].nact[0]=act.data();jobs[n].out[0]=out[n].data()+1;n++;}
  for(auto&o:out)std::fill(o.begin(),o.end(),123456.f);
  auto a=Clock::now();pool.run_split_multi_native(f,jobs.data(),n,false,nullptr);auto b=Clock::now();
  std::string hashes;int idx=0;for(int j=0;j<6;j++){bool remove=false;for(int k=0;k<arm;k++)if(j==(v+k)%6)remove=true;if(remove)continue;auto&o=out[idx++];ck(o.front()==123456.f&&o.back()==123456.f,"guard");for(int z=1;z<=5120;z++)ck(std::isfinite(o[z]),"nonfinite");auto h=hash(o.data()+1,5120*sizeof(float));if(seen[ids[j]])ck(expected[ids[j]]==h,"output consistency");else{seen[ids[j]]=true;expected[ids[j]]=h;}if(!hashes.empty())hashes+=':';hashes+=std::to_string(h);}
  for(int j=n;j<6;j++)ck(std::all_of(out[j].begin(),out[j].end(),[](float z){return z==123456.f;}),"deleted output modified");
  csv<<seq++<<','<<(protocol?"blocked":"matched")<<','<<(regime?"rotating":"hot")<<','<<round<<','<<(warm?"warmup":"measure")<<','<<v<<','<<pos<<','<<arm<<','<<n<<','<<idstr<<','<<rm<<','<<ns(a,b)<<','<<hashes<<'\n';ck(bool(csv),"CSV write");
 };
 const int williams[4][4]={{0,1,3,2},{1,2,0,3},{2,3,1,0},{3,0,2,1}};int rounds=test?1:4, warm=test?1:32, visits=test?2:256;
 for(int protocol=0;protocol<2;protocol++)for(int regime=0;regime<2;regime++)for(int r=0;r<rounds;r++){
  if(!protocol){for(int phase=0;phase<2;phase++){int total=phase?visits:warm;std::vector<int> rows(total);for(int v=0;v<total;v++)rows[v]=v%4;uint32_t seed=0x139a5u+uint32_t(r)*113u+uint32_t(regime)*271u+uint32_t(phase)*991u;for(int i=total-1;i>0;i--)std::swap(rows[i],rows[rng(seed)%(i+1)]);int labels[4]={0,1,2,3};for(int i=3;i>0;i--)std::swap(labels[i],labels[rng(seed)%(i+1)]);for(int v=0;v<total;v++)for(int p=0;p<4;p++)visit(protocol,regime,r,!phase,v,p,labels[williams[rows[v]][p]]);}}
  else for(int p=0;p<4;p++){int arm=williams[r%4][p];{uint64_t sum=0;for(size_t k=0;k<eviction.size();k+=64)sum+=eviction[k];sink=sink+sum;}for(int v=0;v<warm;v++)visit(protocol,regime,r,true,v,p,arm);for(int v=0;v<visits;v++)visit(protocol,regime,r,false,v,p,arm);}
 }
 }
 for(int i=0;i<count;i++)ck(hash(blobs[i].data(),blobs[i].size())==bh[i],"blob modified");ck(hash(act.data(),act.size()*sizeof(block_q8_K))==ah,"activation modified");meta<<"eviction_bytes="<<eviction.size()<<"\neviction_sink="<<sink<<"\nstatus=PASS\n";ck(bool(meta)&&bool(ctl),"output write");return 0;
 }catch(const std::exception&e){fprintf(stderr,"FAIL: %s\n",e.what());return 1;}}
