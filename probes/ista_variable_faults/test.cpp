#include "../ista_variable_caps/caps.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>
namespace basalt::core {
using namespace ista_variable_caps;
struct Alloc { uint64_t b=0,c=0; bool pinned=false; char token=0; char* data(){return &token;} const char* data()const{return &token;} uint64_t bytes()const{return b;} uint64_t capacity()const{return c;} bool allocation_pinned()const{return pinned;} };
struct Pin {uint64_t registered_bytes=0; bool allocation_backed=false;};
struct ExpertTier {
 struct Settings { struct Layer{uint64_t blob_bytes;}; std::vector<Layer> layers; int top_k=6,n_embd=5120,n_ff=2304,expert_cache=2280,diag_tier_ram=-1,diag_tier_vram=-1; uint64_t resident_budget=57ULL<<30; bool diag_tier_frozen=true,route_tail_skip=false,shared_pool=false; struct {std::vector<int> cards{1};} gpus; struct {uint64_t offset=0,n=1ULL<<42; uint64_t size()const{return n;}} range; } s_;
 struct Homes {int main=33,ram=204,file=147,peer=0;} homes_;
 struct Split {bool on()const{return false;}} split_;
 struct File {char token=0; uint64_t n=1ULL<<42; char* data(){return &token;} uint64_t size()const{return n;}} file_;
 struct Reader{bool opened=true;bool is_open()const{return opened;}} reads_;
 int n_layers_=40,n_expert_=384,per_layer_=33,exact_per_layer_=57,ext_per_layer_=24; bool lab302_=false,lab302_attached_=false,lead_on_=false,direct_vram_ssd_=false,ram_places_=false;
 std::vector<int> peers_,base_cap_,rank_,res_,owner_,base_lo_,ram_idx_; int lab302_cap_[40]{},spare_[40]{}; bool ram_compact_[40]{}; char* ram_[40]{}; std::vector<Alloc> ram_allocations_; std::vector<Pin> ram_pins_; uint64_t bad_off=0; bool bad_file=false;
 bool split_stage()const{return false;} bool any_per_expert()const{return false;} int base_n(int)const{return 33;} int ranked(int l,int r)const{return rank_[l*384+r];} uint64_t blob_bytes_at(int l,int)const{return s_.layers[l].blob_bytes;} uint64_t blob_off_at(int,int)const{return bad_file?bad_off:0;} uint64_t ram_bytes()const{uint64_t n=0;for(auto&a:ram_allocations_)n+=a.bytes();return n;}
 bool lab302_begin(uint64_t,std::string&);void lab302_require(bool,int)const;void lab302_slot(int,int)const;bool lab302_map(int,bool,bool)const;bool lab302_ready(std::string&);
 ExpertTier(const std::vector<unsigned char>& b) : rank_(15360,-1),res_(15360,-1),owner_(1320,-1),base_lo_(41),ram_idx_(15360,-1),ram_allocations_(40),ram_pins_(40) {std::array<int,40> n{};for(int i=0;i<15360;i++){int p=20+4*i,l=b.at(p)|(b.at(p+1)<<8),e=b.at(p+2)|(b.at(p+3)<<8);assert(l<40&&e<384&&n[l]<384);rank_[l*384+n[l]++]=e;}for(int l=0;l<40;l++){assert(n[l]==384);s_.layers.push_back({pinned_blob_bytes[l]});base_lo_[l]=33*l;}base_lo_[40]=1320;}
 void seed(){owner_.resize(2280,-1);for(int l=0;l<40;l++){spare_[l]=lab302_cap_[l];auto& a=ram_allocations_[l];a.b=uint64_t(spare_[l]+1)*s_.layers[l].blob_bytes;a.c=(a.b+(2ULL<<20)-1)&~((2ULL<<20)-1);ram_[l]=a.data();ram_pins_[l]={a.b,false};for(int r=0;r<57;r++){int e=ranked(l,r),gpu=r<33?l*33+r:1320+l*24+r-33;res_[l*384+e]=gpu;owner_[gpu]=e;}std::vector<int> held;for(int r=33;r<33+spare_[l];r++)held.push_back(ranked(l,r));std::sort(held.begin(),held.end());for(int i=0;i<spare_[l];i++)ram_idx_[l*384+held[i]]=i;}}
};
#include "../ista_variable_overlay/checks.inc"
}
using namespace basalt::core;
int main(int argc,char**argv){assert(argc==2);std::ifstream f(argv[1],std::ios::binary);assert(f);std::vector<unsigned char>b((std::istreambuf_iterator<char>(f)),{});assert(b.size()>=20+4*15360);uint64_t estimate=ista_variable_caps::Plan(ista_variable_caps::pinned_blob_bytes,33,204,0,[](){ista_variable_caps::Caps c;c.fill(204);return c;}()).baseline().raw;
 unsetenv("LAB302_CAPS");{ExpertTier x(b);x.n_layers_=0;std::string e;assert(x.lab302_begin(0,e)&&!x.lab302_);assert(x.lab302_ready(e));}
 for(const char* mode:{"uniform","variable"}){setenv("LAB302_CAPS",mode,1);auto reject=[&](auto mutate,const char* why){ExpertTier x(b);mutate(x);std::string e;assert(!x.lab302_begin(estimate,e));assert(e==std::string("LAB302 rejected: ")+why);};
 reject([](auto&x){x.n_layers_=39;},"geometry");reject([](auto&x){x.rank_[0]=x.rank_[1];},"rank");reject([](auto&x){std::swap(x.rank_[0],x.rank_[1]);},"rank digest");reject([](auto&x){x.bad_file=true;x.bad_off=x.s_.range.n;},"file");reject([](auto&x){x.s_.layers[0].blob_bytes++;},"layer");reject([](auto&x){x.s_.range.offset=x.file_.n+1;},"geometry");
 {ExpertTier z(b);std::string err;assert(!z.lab302_begin(estimate+1,err)&&err=="LAB302 rejected: budget");}
 ExpertTier x(b);std::string e;assert(x.lab302_begin(estimate,e));x.seed();for(int l=0;l<40;l++)assert(x.lab302_map(l,true,true));assert(x.lab302_ready(e));assert(!x.lab302_ready(e));x.lab302_attached_=false; x.reads_.opened=false;assert(!x.lab302_ready(e));x.reads_.opened=true;
 x.ram_pins_[0].registered_bytes--;assert(!x.lab302_ready(e));x.ram_pins_[0].registered_bytes++;x.ram_pins_[0].registered_bytes=x.ram_allocations_[0].capacity()+1;assert(!x.lab302_ready(e));x.ram_pins_[0].registered_bytes=x.ram_allocations_[0].bytes();x.ram_pins_[0].allocation_backed=true;assert(!x.lab302_ready(e));x.ram_pins_[0].allocation_backed=false;
 int a=x.ranked(0,33),c=x.ranked(0,34), old=x.ram_idx_[c];x.ram_idx_[c]=x.ram_idx_[a];assert(!x.lab302_map(0,true,true));x.ram_idx_[c]=old;int o=x.owner_[0];x.owner_[0]=-1;assert(!x.lab302_map(0,true,true));x.owner_[0]=o;assert(x.lab302_map(0,true,true));x.ram_compact_[0]=true;assert(!x.lab302_map(0,true,true));x.ram_compact_[0]=false;x.lab302_slot(0,0);
 pid_t pid=fork();assert(pid>=0);if(!pid){x.lab302_slot(0,x.lab302_cap_[0]);_exit(0);}int status;assert(waitpid(pid,&status,0)==pid);assert(WIFEXITED(status)&&WEXITSTATUS(status)==114);fprintf(stdout,"PASS %s geometry rank digest file layer pin map slot\n",mode);
 }
 setenv("LAB302_CAPS","bad",1);ExpertTier x(b);std::string e;assert(!x.lab302_begin(estimate,e)&&e=="LAB302 rejected: mode");puts("PASS disabled and invalid mode");}
