#pragma once
#include <array>
#include <charconv>
#include <cstdint>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

// No Metalium declarations: the same predicates are exercised by the CPU-only fixtures.
namespace preflight {
using U = std::uint64_t;
using Words = std::vector<std::uint32_t>;
inline void require(bool ok,const char* why) { if (!ok) throw std::runtime_error(why); }
struct Guards {
    bool sanitizer,watcher,lightweight,llk_asserts,linked_noc;
    std::string watcher_hash,sanitizer_hash;
    std::set<std::string> disabled;
    bool operator==(const Guards&) const = default;
};
struct Policy {
    unsigned rows;
    int chip;
    std::string kernel_dir,cache_root;
    Guards guards;
    bool operator==(const Policy&) const = default;
};
inline void guard(const Policy& p,const Guards& actual) {
    require((p.rows==1||p.rows==8) && p.chip>=0,"invalid specialization/target");
    require(p.kernel_dir.starts_with('/') && p.cache_root.starts_with('/') &&
            !p.guards.watcher_hash.empty() && !p.guards.sanitizer_hash.empty(),"missing reviewed policy");
    require(!p.guards.sanitizer && !actual.sanitizer,"T112 LLK sanitizer unsupported: stop");
    require(p.guards==actual,"runtime guards differ from reviewed policy");
}
struct Spec { U id,page,depth,height,format,dram_pages; };
constexpr std::array<Spec,5> spec{{{0,512,8,8,5,16},{1,320,8,32,15,16},{2,4096,1,32,0,2},
                                   {17,1024,4,8,0,4},{16,512,1,8,5,1}}};
struct Binding {
    U index,uid,generation,cb_ptr,base,bytes,page,depth,format,height,width,faces,fh,fw,partial;
    U buffer_ptr,allocation,dram,dram_bytes,dram_page,dram_pages;
    bool local_single,ordinary_tile,replicated_dram;
    bool operator==(const Binding&) const = default;
};
struct Kernel {
    U handle,ptr;
    std::string source,full_name;
    Words cta,rta,text;
    bool plain,single,correct_role;
    bool operator==(const Kernel&) const = default;
};
struct Snapshot {
    Policy policy;
    U dev,queue,workload,program,context,build_key,l1_begin,l1_end;
    std::array<Binding,5> bindings;
    std::array<Kernel,3> kernels;
    bool operator==(const Snapshot&) const = default;
};
inline void unique(std::set<U>& s,U value) { require(s.insert(value).second,"duplicate identity"); }
inline void verify(const Snapshot& s) {
    guard(s.policy,s.policy.guards);
    require(s.dev&&s.queue&&s.workload&&s.program,"missing instance");
    require(s.l1_begin && s.l1_begin<s.l1_end && s.l1_end<=1ULL<<32,"invalid L1 window");
    std::set<U> cbids,cbptrs,bufptrs,allocs,dram,handles,kptrs;
    Words reads,writes;
    for (unsigned i=0;i<5;++i) {
        const auto& a=s.bindings[i]; const auto& e=spec[i];
        require(a.index==e.id && a.cb_ptr && a.buffer_ptr && a.local_single && a.ordinary_tile && a.replicated_dram,"CB kind");
        unique(cbids,a.uid); unique(cbptrs,a.cb_ptr); unique(bufptrs,a.buffer_ptr); unique(allocs,a.allocation); unique(dram,a.dram);
        require(a.page==e.page && a.bytes==e.page*e.depth && a.depth==e.depth && a.format==e.format,"CB format/size");
        require(a.height==e.height && a.width==32 && a.fw==16 && a.fh==(e.height==8?8:16) &&
                a.faces==(e.height==8?2:4) && a.partial==(e.height==8),"CB tile geometry");
        require(a.base>=s.l1_begin && a.base<s.l1_end && a.bytes<=s.l1_end-a.base && !(a.base%64),"CB address");
        for (unsigned j=0;j<i;++j) {
            const auto& b=s.bindings[j];
            require(a.base+a.bytes<=b.base || b.base+b.bytes<=a.base,"CB overlap");
        }
        require(a.dram && a.dram<=UINT32_MAX && a.dram%64==a.base%64 && a.dram_page==e.page &&
                a.dram_pages==e.dram_pages && a.dram_bytes==e.page*e.dram_pages &&
                a.dram_bytes<=(1ULL<<32)-a.dram,"DRAM span/layout");
        (i<3?reads:writes).push_back(static_cast<uint32_t>(a.dram));
    }
    const std::string names[]={"reader","writer","compute"};
    const Words cta[]={{2,512,2,320,2,4096},{2,1024,2,512},{16,s.policy.rows}};
    const Words rta[]={reads,writes,{}};
    for(unsigned i=0;i<3;++i) {
        const auto& k=s.kernels[i];
        unique(handles,k.handle); unique(kptrs,k.ptr);
        require(k.ptr && k.plain && k.single && k.correct_role,"kernel config");
        require(k.source==s.policy.kernel_dir+"/"+names[i]+".cpp" && k.cta==cta[i] && k.rta==rta[i],"kernel identity or args");
        require(k.text.size()==(i==2?3:1),"binary count");
        for(auto n:k.text) require(n>0,"empty text");
        auto prefix=names[i]+"/";
        require(k.full_name.starts_with(prefix)&&k.full_name.ends_with('/')&&k.full_name.size()>prefix.size()+1,"kernel name");
        U hash=0;
        auto end=k.full_name.data()+k.full_name.size()-1;
        auto parsed=std::from_chars(k.full_name.data()+prefix.size(),end,hash);
        require(parsed.ec==std::errc{} && parsed.ptr==end && k.full_name==prefix+std::to_string(hash)+"/","invalid kernel suffix");
    }
}
inline void unchanged(const Snapshot& before,const Snapshot& now) {
    verify(now);
    require(before==now,"assignment changed since prepare");
}
} // namespace preflight
