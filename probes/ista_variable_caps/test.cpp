#include "caps.hpp"
#include <cassert>
#include <iostream>
#include <limits>
using namespace ista_variable_caps;
template<class F> void rejected(F f) { bool yes=false; try { f(); } catch (const std::exception&) { yes=true; } assert(yes); }
int main() {
  Caps caps; caps.fill(204);
  for (int p=30;p<=33;++p) {
    Plan plan(pinned_blob_bytes,p,204,0,caps);
    assert(plan.total().raw == 299151360ULL*205);
    assert(plan.total().raw == plan.baseline().raw && plan.total().padded == plan.baseline().padded);
    assert(plan.spare_per_layer()==1);
    for (std::size_t l=0;l<layers;++l) {
      assert(plan.file_counts()[l] == 384-p-204);
      assert(plan.raw_by_layer()[l]==205*pinned_blob_bytes[l]);
      assert(plan.padded_by_layer()[l]==round_up(plan.raw_by_layer()[l],alignment));
      assert(plan.placement(l,p-1)==Placement::primary);
      assert(plan.placement(l,p)==Placement::ram);
      assert(plan.placement(l,p+203)==Placement::ram);
      assert(plan.placement(l,p+204)==Placement::file);
      assert(plan.placement(l,383)==Placement::file);
    }
    rejected([&]{plan.placement(40,0);}); rejected([&]{plan.placement(0,384);});
  }
  caps[0]=203; caps[1]=205;
  Plan mixed(pinned_blob_bytes,31,204,0,caps);
  assert(mixed.total().raw==mixed.baseline().raw);
  assert(mixed.file_counts()[0]==150 && mixed.file_counts()[1]==148);
  caps.fill(204);
  auto wrong=pinned_blob_bytes; ++wrong[39];
  rejected([&]{Plan x(wrong,31,204,0,caps);});
  rejected([&]{Plan x(pinned_blob_bytes,29,204,0,caps);});
  rejected([&]{Plan x(pinned_blob_bytes,34,204,0,caps);});
  rejected([&]{Plan x(pinned_blob_bytes,31,203,0,caps);});
  rejected([&]{Plan x(pinned_blob_bytes,31,204,1,caps);});
  caps[0]=149; rejected([&]{Plan x(pinned_blob_bytes,31,204,0,caps);});
  caps[0]=223; rejected([&]{Plan x(pinned_blob_bytes,31,204,0,caps);});
  caps.fill(204); caps[0]=205; rejected([&]{Plan x(pinned_blob_bytes,31,204,0,caps);});
  caps.fill(204); caps[0]=201; rejected([&]{Plan x(pinned_blob_bytes,31,204,0,caps);});
  check_budget({100,100},{100+16*mib,100+16*mib});
  rejected([]{check_budget({101,100},{100,100});});
  rejected([]{check_budget({100,101},{100,100});});
  rejected([]{check_budget({0,100},{16*mib+1,100});});
  rejected([]{check_budget({100,0},{100,16*mib+1});});
  assert(round_up(0,alignment)==0 && round_up(alignment,alignment)==alignment && round_up(alignment+1,alignment)==2*alignment);
  assert(charge(0,1).raw==1 && charge(0,1).padded==alignment);
  auto max=std::numeric_limits<std::uint64_t>::max();
  rejected([&]{add(max,1);}); rejected([&]{multiply(max,2);});
  rejected([&]{round_up(max,2);}); rejected([]{round_up(1,0);});
  rejected([&]{charge(max,1);}); rejected([&]{charge(1,max);});
  std::cout << "T299 CPU checks passed\n";
}
