#include "../ista_variable_caps/caps.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <set>
#include <stdexcept>
#include <vector>
using namespace ista_variable_caps;
using Rows=std::array<std::vector<int>,layers>;
static uint32_t u32(const std::vector<unsigned char>& b,size_t p){if(p+4>b.size())throw std::runtime_error("truncated");return uint32_t(b[p])|(uint32_t(b[p+1])<<8)|(uint32_t(b[p+2])<<16)|(uint32_t(b[p+3])<<24);}
static Rows parse(const std::vector<unsigned char>& b){
 if(b.size()<20||u32(b,4)!=40||u32(b,8)!=384||u32(b,16)>u32(b,12)||u32(b,16)!=40*384||b.size()<20+4*40*384)throw std::runtime_error("profile header");
 Rows rows; std::array<std::array<bool,384>,40> seen{};
 for(size_t i=0;i<40*384;i++){size_t p=20+4*i;int l=b[p]|b[p+1]<<8,e=b[p+2]|b[p+3]<<8;if(l>=40||e>=384||seen[l][e])throw std::runtime_error("profile pair");seen[l][e]=true;rows[l].push_back(e);}
 for(auto& r:rows)if(r.size()!=384)throw std::runtime_error("rank row");return rows;
}
static bool expect_bad(const std::vector<unsigned char>& b){try{parse(b);return false;}catch(const std::exception&){return true;}}
int main(int argc,char**argv){if(argc!=2)return 2;std::ifstream f(argv[1],std::ios::binary);if(!f)throw std::runtime_error("open");std::vector<unsigned char>b((std::istreambuf_iterator<char>(f)),{});auto ranks=parse(b);
 uint64_t digest=14695981039346656037ull;for(auto& row:ranks)for(int id:row){digest^=uint64_t(id);digest*=1099511628211ull;}
 auto bad=b;bad.resize(19);assert(expect_bad(bad));bad=b;bad[4]=39;assert(expect_bad(bad));bad=b;std::copy(bad.begin()+20,bad.begin()+24,bad.begin()+24);assert(expect_bad(bad));bad=b;bad[20]=40;bad[21]=0;assert(expect_bad(bad));
 Caps varied={222,222,222,222,222,222,203,216,207,190,194,177,212,222,180,222,153,208,191,222,172,205,198,222,174,153,183,219,156,217,214,205,222,222,211,211,208,222,222,222}; Caps uniform;uniform.fill(204);
 int growth=0,shrink=0;for(int c:varied){growth+=c>204;shrink+=c<204;}assert(growth&&shrink);
 for(int primary=30;primary<=33;primary++)for(int total:{53,55,57}){ Rows baseline_selected; for(auto caps:{uniform,varied}){
  Plan plan(pinned_blob_bytes,primary,204,0,caps);int copies=total-primary;assert(copies>0);
  for(size_t l=0;l<layers;l++){
   std::vector<int> held,main,files,seed;for(int r=0;r<384;r++){auto p=plan.placement(l,r); // T003 place_of_rank: no peer, main > 0
    auto native=r<primary?Placement::primary:r<primary+caps[l]?Placement::ram:Placement::file;assert(p==native);
    if(p==Placement::primary)main.push_back(ranks[l][r]);else if(p==Placement::ram)held.push_back(ranks[l][r]);else files.push_back(ranks[l][r]);}
   assert(main.size()==size_t(primary)&&held.size()==size_t(caps[l])&&files.size()==size_t(384-primary-caps[l]));
   std::set<int> all;for(auto* v:{&main,&held,&files})for(int id:*v)assert(all.insert(id).second);assert(all.size()==384);
   // T003 seed_copies visits ranks in order, selecting RAM residents not already main.
   for(int r=0;r<384 && int(seed.size())<copies;r++)if(plan.placement(l,r)==Placement::ram)seed.push_back(ranks[l][r]);
   assert(int(seed.size())==copies);for(int i=0;i<copies;i++)assert(seed[i]==ranks[l][primary+i]);
   std::sort(held.begin(),held.end());assert(std::adjacent_find(held.begin(),held.end())==held.end());std::array<int,384> slot_of;slot_of.fill(-1);for(size_t slot=0;slot<held.size();slot++)slot_of[held[slot]]=int(slot);for(int r=0;r<384;r++){int slot=slot_of[ranks[l][r]];if(plan.placement(l,r)==Placement::ram){assert(slot>=0&&slot<caps[l]);assert(held[slot]==ranks[l][r]);}else assert(slot==-1);} // proposed per-layer spare = cap
   assert(caps[l]>=copies);auto selected=main;selected.insert(selected.end(),seed.begin(),seed.end());assert(selected.size()==size_t(total));if(caps==uniform)baseline_selected[l]=selected;else assert(selected==baseline_selected[l]);
  }
 }}
 bool rejected=false;try{auto c=uniform;c[0]=223;Plan p(pinned_blob_bytes,31,204,0,c);}catch(const std::exception&){rejected=true;}assert(rejected);
 rejected=false;try{auto c=uniform;c[0]=205;Plan p(pinned_blob_bytes,31,204,0,c);}catch(const std::exception&){rejected=true;}assert(rejected);
 Plan p(pinned_blob_bytes,31,204,0,varied);std::cout<<"rank_fnv1a64="<<std::hex<<digest<<std::dec<<"\n"<<"growth_layers="<<growth<<" shrink_layers="<<shrink<<"\n"<<"baseline_raw="<<p.baseline().raw<<" baseline_padded="<<p.baseline().padded<<" candidate_raw="<<p.total().raw<<" candidate_padded="<<p.total().padded<<"\nPASS 24 configurations\n";
}
