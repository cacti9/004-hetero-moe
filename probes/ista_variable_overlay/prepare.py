"""Generate a private sparse overlay; refuses to overwrite any destination."""
from pathlib import Path
from hashlib import sha256
import sys

here = Path(__file__).resolve().parent
base = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2])
h = 'include/basalt/core/expert_tier.hpp'
c = 'src/core/expert_tier'
pins = {h:'89422c9b6c68333a6abf365a0d141db0e6972b52bb813c97167003999f682d93',
 c+'.cpp':'f5f63621323148d5c6d684a0daadc3288da758b87b08fee201a73f8750038a7c',
 c+'_ram.cpp':'14f644ef45fbb50208103921e84b5a4291c29f4794983ee2e65b9e014d441c2b',
 c+'_lookup.cpp':'7c3de7a5aa17f0b9588312d06b49826801292d507a3a3d966d029dc62ed0334b',
 c+'_plan.cpp':'c23e76e91b94d56b78efffdee156fee603fb1316a45c6f58c5ab24b8de970dbe'}
files={}
for f,sha in pins.items():
    raw=(base/f).read_bytes()
    if sha256(raw).hexdigest()!=sha: raise ValueError(f)
    files[f]=raw.decode()

def sub(old,new,n=1):
    if files[f].count(old)!=n: raise ValueError((f,old,files[f].count(old)))
    files[f]=files[f].replace(old,new)

def after(old,new): sub(old,old+'\n'+new)
def before(old,new): sub(old,new+'\n'+old)

f=h
before('    const ExpertTierSpec s_;','''    bool lab302_ = false, lab302_attached_ = false;
    int lab302_cap_[40]{};
    uint64_t lab302_visits_ = 0, lab302_active_ = 0, lab302_bytes_ = 0, lab302_groups_ = 0;
    uint64_t lab302_route_ = 14695981039346656037ULL;
    bool lab302_begin(uint64_t estimate, std::string& err);
    void lab302_require(bool pass, int site) const;
    void lab302_slot(int l, int slot) const;
    bool lab302_map(int l, bool attached, bool initial) const;
    bool lab302_ready(std::string& err);
    int lab302_cover(int l) const { return lab302_ ? lab302_cap_[l] : cover_; }''')

f=c+'.cpp'
before('    if (!load_ram(reads, err)) return false;', '    if (!lab302_begin(est_ram_bytes, err)) return false;')
sub('blob_bytes * (uint64_t) cover_;','blob_bytes * (uint64_t) lab302_cover(l);')
before('    basalt::log::info(s_.area.c_str(), "expert homes of %d per layer:', '    if (!lab302_)')
sub('    program::warn_spill(spill(),','    if (!lab302_) program::warn_spill(spill(),')
after('uint8_t* ExpertTier::ram_ptr(int layer, int e) const {','    if (lab302_) lab302_require(layer>=0 && layer<40 && e>=0 && e<384,2);')
after('    const int32_t r = ram_idx_[(size_t) layer * n_expert_ + e];','    if (lab302_) lab302_slot(layer,r);')
after('    await_reads(read_err);   // the reads write into the RAM tier or staging ring freed below','''    if (lab302_attached_) {
        lab302_require(read_err.empty() && !reads_.busy() && lab302_groups_==uint64_t(read_),3);
        for(int l=0;l<40;++l) lab302_require(lab302_map(l,true,false),4);
        std::fprintf(stderr,"LAB302 settled visits=%llu active=%llu groups=%llu bytes=%llu route=%016llx\\n",
          (unsigned long long)lab302_visits_,(unsigned long long)lab302_active_,(unsigned long long)lab302_groups_,
          (unsigned long long)lab302_bytes_,(unsigned long long)lab302_route_);
    }''')

f=c+'_ram.cpp'
files[f]='#include <cstdio>\n#include <cstdlib>\n#include "lab302_caps.hpp"\n'+files[f]
after('namespace basalt::core {', (here/'checks.inc').read_text())
sub('    int most = cover_;','    int most = lab302_ ? 0 : cover_;')
after('        std::vector<int> held;', '''        auto placement = homes_;
        if (lab302_) { placement.ram=lab302_cap_[l]; placement.file=351-placement.ram; }''')
sub('place_of_rank(homes_,','place_of_rank(placement,')
before('        std::sort(held.begin(), held.end());','''        if(lab302_ && (n_main!=33 || n_peer || held.size()!=size_t(lab302_cap_[l]))){err="LAB302 placement";return false;}''')
sub('spare_[(size_t) l] = cover_;','spare_[(size_t) l] = lab302_cover(l);')
sub('(uint64_t) (cover_ + 1)','(uint64_t) (lab302_cover(l) + 1)',2)
before('    const bool huge = !core::pin_reaches_cma(ram_total);','    if(lab302_ && ram_total!=61350084608ULL){err="LAB302 padded";return false;}')
after('        ram_[(size_t) l] = ram_allocations_[(size_t) l].data();','''        if(lab302_ && (!ram_[l] || !lab302_map(l,false,true) || ram_allocations_[l].bytes()!=span ||
           ram_allocations_[l].capacity()!=core::ram_padded(span))){err="LAB302 allocation";return false;}''')
sub('blob_bytes * (uint64_t) cover_;','blob_bytes * (uint64_t) lab302_cover(l);')
for tag in ['RAM expert tier %.1f GiB (%d of %d experts per layer)', 'VRAM expert tier seed: %lld']:
    before('    basalt::log::info(s_.area.c_str(), "'+tag,'    if (!lab302_)')
before('    // Drop the experts\' file pages','''    if(lab302_){
        if(ram_pins_.size()!=40){err="LAB302 pin count";return false;}
        for(int l=0;l<40;++l) if(ram_pins_[l].registered_bytes<ram_allocations_[l].bytes()){
            err="LAB302 incomplete registration";return false;
        }
    }''')
before('    open_fetch_scratch();','    if(!lab302_ready(err)) return false;')

f=c+'_lookup.cpp'
sub('(uint64_t) (cover_ + 1)','(uint64_t) (lab302_cover(l) + 1)')
after('bool ExpertTier::lookup(int layer, const int32_t* ids, int k, Lookup& lk, std::string& err) {','''    if(lab302_){
        lab302_require(lab302_attached_ && layer>=0 && layer<40 && k>0 && k<=kMaxK && ids && reads_.is_open(),5);
        auto mix=[&](int i){lab302_route_=(lab302_route_^uint64_t(i))*1099511628211ULL;};
        mix(layer); mix(k);
        for(int i=0;i<k;++i){lab302_require(ids[i]>=0 && ids[i]<384,6);mix(ids[i]);}
        ++lab302_visits_;
    }''')
before('        ram_idx_[base + e] = slot;', '        if(lab302_) lab302_slot(layer,slot);')
before('    read_ += (int64_t) blobs_.size();','''    if(lab302_){
        lab302_require(lab302_map(layer,true,false),7);
        ++lab302_active_;
        lab302_groups_+=blobs_.size(); lab302_bytes_+=blobs_.size()*el.blob_bytes;
    }''')
after('    if (reads_.wait(err)) return true;', '    if(lab302_) lab302_require(false,8);')
for tag in ['void ExpertTier::apply(const Pending& p) {','void ExpertTier::apply(const PeerMove& m) {',
            'int32_t ExpertTier::claim(int layer, int e, const uint8_t* src, cudaStream_t stream, bool homes_too, bool whole, bool later) {']:
    after(tag,'    if(lab302_) lab302_require(false,9);')

f=c+'_plan.cpp'
for tag in ['shrink_ext(int64_t keep_bytes)','lend_all()','lend_bytes(uint64_t miss, bool scratch, uint64_t preserve, int staged_layers)',
            'reclaim_to(int64_t boundary, std::string& err)','replan(int64_t mib, std::string& err)','restore_enqueue(bool ranked_too)']:
    after('ExpertTier::'+tag+' {','    if(lab302_) lab302_require(false,10);')
before('    const int64_t n = ext_n_;','    if(lab302_) lab302_require(!lab302_attached_ && ext_n_==24,11);')
files['src/core/lab302_caps.hpp']=(here.parent/'ista_variable_caps/caps.hpp').read_text()
if out.resolve().is_relative_to(base): raise ValueError('output inside original tree')
out.mkdir(mode=0o700)
for f,text in files.items():
    path=out/f
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as stream: stream.write(text)
    print(sha256(path.read_bytes()).hexdigest(),f)
