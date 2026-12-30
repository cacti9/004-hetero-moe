"""T420: immutable type-39 primary arena; scalar IQ storage for extension, host and file."""
import hashlib,os,struct,subprocess as sp
from build10 import need,change,sha,base,DEST
from install_p150 import IQ1,stamp
import p150_native as native
import bank14
P=12;RAM=210;TOTAL=32;MX=18800640

def header(wd):
    # Use only the pinned v5 file's own offsets for IQ. Never stride that file using MX sizes.
    start,rows,ids,guard,_=bank14.inputs();need((DEST/'mxfp4_hot/ids.bin').read_bytes()==ids,'aligned profile')
    iq=DEST/IQ1;before=stamp(iq)
    with iq.open('rb') as f:
        head=f.read(8192);need(struct.unpack_from('<8sIIQ',head)==(b'BASALTMF',2,14,241049124689),'IQ part')
        sections={}
        for i in range(14):
            key,o,n,d=struct.unpack_from('<64sQQ32s',head,64+128*i);sections[key.rstrip(b'\0')]=o,n,d
        o,n,d=sections[b'experts.layout'];need(n<4096,'layout length');f.seek(o);raw=f.read(n);need(hashlib.sha256(raw).digest()==d,'IQ layout')
    layout=[list(map(int,x.split())) for x in raw.splitlines()[1:]]
    need(len(layout)==40 and stamp(iq)==before,'IQ identity');inv=[];off=0
    for l,(idx,gu,down,pos,size) in enumerate(layout):
        need(idx==l and gu in (19,16,29) and down in (16,17,19,22,29) and pos==off and size%256==0,'original layout')
        off+=384*size;row=rows[l];inv.append([row.index(e) for e in range(384)])
        cpu=set(row[P:17]+row[92:P+75+RAM]);hot=set(row[17:92]);fixed=set(row[:P]);seed=set((row[P:17]+row[92:])[:TOTAL-P])
        need(len(cpu)==RAM and seed<=cpu and not cpu&(fixed|hot) and not fixed&hot and len(fixed|hot|cpu)==P+75+RAM,'placement')
        for e,r in enumerate(inv[-1]):
            need((r<P)==(e in fixed) and (17<=r<92)==(e in hot),'ID map')
            if r<P:need(start+MX*(l*384+e+1)<=14680064+288777830400,'MX span')
    need(off==sections[b'experts'][1]==114874122240,'IQ expert span');guard()
    def arr(r):return '{'+','.join(map(str,r))+'}'
    inp=native.PARTS[0];stat=stamp(inp)
    code='''#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
namespace hy15 {
constexpr int primary=%d, homes=%d, cap=%d;
constexpr uint64_t bytes=18800640, stripe=bytes*40;
constexpr unsigned short rank[40][384]={%s};
constexpr int gu[40]=%s, down[40]=%s, iq[40]=%s;
inline bool mx(int l,int e) {return unsigned(l)<40 && unsigned(e)<384 && rank[l][e]<primary;}
inline uint64_t offset(int l,int e) {return 14680064ull+bytes*(l*384+e);}
// The startup plan borrows this descriptor. Keep it open for supervision until exit.
inline int source() {
    static const int fd=[] {
        const char* name=std::getenv("BASALT_HYBRID_MX");
        if (!name || std::strcmp(name,"%s")) return -1;
        int f=open(name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);struct stat s{};
        if (f<0) return -1;
        if (fstat(f,&s)||!S_ISREG(s.st_mode)||s.st_uid!=getuid()||s.st_ino!=%dull||s.st_nlink!=1||s.st_size!=%dull||
            s.st_mtim.tv_sec*1000000000ll+s.st_mtim.tv_nsec!=%dll||s.st_ctim.tv_sec*1000000000ll+s.st_ctim.tv_nsec!=%dll){close(f);return -1;}
        return f;
    }();return fd;
}
}
'''%(P,RAM,TOTAL,',\n'.join(map(arr,inv)),*[arr([x[j] for x in layout]) for j in [1,2,4]],inp,*stat[1:])
    (wd/'hy15.hpp').write_text(code)
    (wd/'test.cpp').write_text('''#include "hy15.hpp"
#include <cassert>
int main(){using namespace hy15;assert(source()<0);unsigned long long iq_total=0;
for(int l=0;l<40;++l){int seen[384]={};iq_total+=iq[l];int a=0,b=0,c=0;
for(int e=0;e<384;++e){int r=rank[l][e];assert(r<384 && !seen[r]++);assert(mx(l,e)==(r<primary));
a+=mx(l,e);b+=r>=17 && r<92;c+=(r>=primary && r<17)||(r>=92 && r<primary+75+homes);
assert(offset(l,e)==14680064ull+(384*l+e)*18800640ull);}
assert(a==primary && b==75 && c==homes && !mx(l,-1) && !mx(l,384));}
assert(iq_total==299151360ull);std::printf("PASS T420 metadata 15360 IDs: primary=%d MX bytes=%llu, ext=%d IQ bytes=%llu, RAM=%d IQ bytes=%llu\\n",primary,(unsigned long long)stripe*primary,cap-primary,iq_total*(cap-primary),homes,iq_total*homes);}
''')
    sp.run(['g++','-std=c++20','-O1','test.cpp','-o','test'],cwd=wd,check=True);sp.run([wd/'test'],check=True)

def core():
    paths=[base/'T401/ram/expert_tier.cpp',base/'T407/twin/ram2/expert_tier_ram.cpp',base/'T392/src/src/core/expert_tier_plan.cpp',base/'T392/src/src/core/expert_tier_lookup.cpp']
    need(list(map(sha,paths))==['525a23988e35a8f624965e3a00a1a788affbab81a3e629d9650209bf5f261223','47cae2bd38b2d1ffb02368787757993d5c0aeb9121d429f90280807a3cf87504','c23e76e91b94d56b78efffdee156fee603fb1316a45c6f58c5ab24b8de970dbe','fe27d6f8f65bfea7e74f5fb32dfa63da7f19ad60b17e5a93953f2ea6ccea94ff'],'tier pins')
    init,ram,plan,lookup=[p.read_text() for p in paths]
    init=change(init,'const int start=bh_->exclusive()?55:245;', '''if (!bh_->exclusive() || hy15::source()<0 || one_each_ram!=299151360 || s_.diag_tier_vram!=hy15::cap || s_.diag_tier_ram!=hy15::homes || s_.resident_budget!=63887638528ull) {err="hybrid identity";return false;}
            constexpr int start=17;
            for(int l=0;l<40;++l){const auto& x=s_.layers[l];if(x.gu_type!=hy15::gu[l]||x.d_type!=hy15::down[l]||x.blob_bytes!=uint64_t(hy15::iq[l])){err="hybrid IQ metadata";return false;}}''')
    init=change(init,'if (bh_->owns(l,ranked(l,r))!=own','if (hy15::rank[l][ranked(l,r)]!=r || bh_->owns(l,ranked(l,r))!=own')
    init=change(init,'    const bool unified = core::current_device_unified_memory();','    if(!bh_){err="hybrid bank required";return false;}\n    const bool unified = core::current_device_unified_memory();')
    init=change(init,'reserve.homes + vram_floor, one_each, reserve.per_off, n_expert_','reserve.homes + vram_floor, hy15::stripe, reserve.per_off, hy15::primary')
    init=change(init,'/*allow_weighted=*/false) : (uint64_t) homes * one_each;', '/*allow_weighted=*/false) : (uint64_t) homes * hy15::stripe;')
    init=change(init,'    if (!open_base(per_layer_, err)) return false;', '''    std::fprintf(stderr,"HY15 budget main=%d ram=%d free=%llu reserve=%llu floor=%llu base=%llu\\n",homes_.main,homes_.ram,(unsigned long long)free_b,(unsigned long long)reserve.homes,(unsigned long long)vram_floor,(unsigned long long)(hy15::stripe*hy15::primary));
    if(homes_.main!=hy15::primary||homes_.ram!=hy15::homes||unified||direct_vram_ssd_||!peers_.empty()){err="hybrid primary does not fit";return false;}
    if (!open_base(per_layer_, err)) return false;''')
    ram=change(ram,'homes_.main<=0 || homes_.main>55 || homes_.ram+homes_.main<=55','homes_.main!=hy15::primary || homes_.ram!=hy15::homes')
    for a,b in [('r<55) || (r>=55+count','r<17) || (r>=17+count'),('RAM_ranks=%d:54,','RAM_ranks=%d:16,'),('first,55+count','first,17+count')]:ram=change(ram,a,b)
    ram=change(ram,'spare_[(size_t) l] = cover_;   // one more RAM place per layer takes the experts on the move','spare_[(size_t) l] = -1; // MX primaries are fixed, never swap to IQ RAM')
    ram=change(ram,'    const int experts_file = plan.file_fd(s_.fd);','    const int experts_file = plan.file_fd(s_.fd);\n    const int mx_file = plan.file_fd(hy15::source());')
    ram=change(ram,'                    it.dev = const_cast<uint8_t*>(slot_ptr(home));','''                    if(!hy15::mx(l,e) || ram_idx_[idx]>=0 || home>=base_slots() || slot_cap(l,home)!=hy15::bytes) {err="hybrid load mismatch";return false;}
                    it.file=mx_file;it.off=hy15::offset(l,e);it.bytes=hy15::bytes;
                    it.dev = const_cast<uint8_t*>(slot_ptr(home));''')
    ram=change(ram,'        if ((size_t) slot < base_cap_.size()) return base_cap_[(size_t) slot];','        if (bh_ && homes_.main==hy15::primary) return hy15::bytes;\n        if ((size_t) slot < base_cap_.size()) return base_cap_[(size_t) slot];')
    ram=change(ram,'    if (!land_ram(err)) return false;', '''    if (std::getenv("BH_VERIFY")) {
        std::vector<uint8_t> ref(hy15::bytes),actual(hy15::bytes);int checked=0;
        for(int l=0;l<40;++l)for(int r=0;r<hy15::primary;++r){
            int e=ranked(l,r),slot=res_[l*384+e];
            if(slot<0||slot>=base_slots()||pread(hy15::source(),ref.data(),ref.size(),hy15::offset(l,e))!=(ssize_t)ref.size()||
               cudaMemcpy(actual.data(),slot_ptr(slot),actual.size(),cudaMemcpyDeviceToHost)!=cudaSuccess||ref!=actual){err="MX primary readback failed";return false;}
            ++checked;
        }
        std::fprintf(stderr,"HY15 readback records=%d bytes=%llu\\n",checked,(unsigned long long)checked*hy15::bytes);
    }
    if (!land_ram(err)) return false;''')
    plan=change(plan,'    for (int32_t s : order)\n        slot_bytes.push_back((int64_t) (any_tiered ? base_cap_[(size_t) s] : s_.layers[(size_t) layer_of[(size_t) s]].blob_bytes));','''    if(any_tiered || seg || !bh_ || homes_.main!=hy15::primary || nb!=40*hy15::primary){err="unexpected base layout";return false;}
    slot_bytes.assign(nb,hy15::bytes);''')
    plan=change(plan,'bool ExpertTier::place_with_reloc(int layer, int e, bool allow_base, uint64_t stamp) {','''bool ExpertTier::place_with_reloc(int layer, int e, bool allow_base, uint64_t stamp) {
    if(allow_base || hy15::mx(layer,e) || bh_->owns(layer,e))return false;''')
    plan=change(plan,'bool ExpertTier::grow_finish() { return finish_bulk(); }','''bool ExpertTier::grow_finish() {
    if(!finish_bulk())return false;
    int gpu=0,hot=0,conflicts=0;
    for(int l=0;l<40;l++)for(int r=0;r<384;r++){
        int e=ranked(l,r),j=l*384+e,slot=res_[j];bool card=bh_->owns(l,e),mx=hy15::mx(l,e);
        hot+=card;
        if(card && (slot>=0 || ram_idx_[j]>=0))++conflicts;
        if(mx!=(slot>=0 && slot<base_slots()) || (mx && ram_idx_[j]>=0))++conflicts;
        if(slot>=0){++gpu;if(size_t(slot)>=owner_.size() || owner_[slot]!=e || (token_==0 && r>=(per_layer_+ext_per_layer_+(r>=92?75:0))))++conflicts;}
    }
    if(std::getenv("BH_VERIFY"))std::fprintf(stderr,"BH occupancy step=%lld gpu=%d slots=%zu hot=%d conflicts=%d\\n",(long long)token_,gpu,owner_.size(),hot,conflicts);
    return !conflicts && hot==3000 && owner_.size()<=40*hy15::cap && (token_ || size_t(gpu)==owner_.size());
}''')
    lookup=change(lookup,'        lk.peer[i] = nullptr;\n        if (s >= 0) {','''        if(hy15::mx(layer,e)!=(s>=0 && s<base_slots())){err="hybrid residency changed";return false;}
        lk.peer[i] = nullptr;
        if (s >= 0) {''')
    lookup=change(lookup,'    const int32_t slot = oldest_slot(layer, homes_too, best, bytes);','''    if(hy15::mx(layer,e) || bh_->owns(layer,e))return -1;
    const int32_t slot = oldest_slot(layer, false, best, bytes);''')
    return dict(zip([p.name for p in paths],[init,ram,plan,lookup]))
