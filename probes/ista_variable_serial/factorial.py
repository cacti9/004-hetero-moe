"""T313: add a second, independent control for the fixed-GPU diagnostic."""
from pathlib import Path
import hashlib,sys
lab = Path(__file__).resolve().parents[2]
src=lab/'.scratch/T310'
out=lab/'.scratch/T313/overlay'
manifest=(src/'manifest').read_bytes()
if hashlib.sha256(manifest).hexdigest()!='2f4456150433a9b8adbc1c1dbfca6b496b0f9236644f18bbd50d7047a61f5b91': raise ValueError('inputs')
files={}
for line in manifest.decode().splitlines():
    sha,f=line.split()
    data=(src/'overlay'/f).read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha: raise ValueError(f)
    files[f]=data.decode()

def sub(old,new):
    if files[f].count(old)!=1: raise ValueError(old)
    files[f]=files[f].replace(old,new)

f='include/basalt/core/expert_tier.hpp'
sub('    bool lab310_wait_=false;', '''    bool lab310_wait_=false;
    bool lab313_first_=false;
    uint64_t lab313_evicted_=0, lab313_changed_=0;''')

f='src/core/expert_tier_ram.cpp'
sub('    if (!mode) return true;', '''    const char* victim=std::getenv("LAB313_VICTIM");
    if (!mode && !victim) return true;
    if (!mode || !victim || (std::string(victim)!="stock" && std::string(victim)!="duplicate")){
        err="LAB313 invalid mode";return false;
    }
    lab313_first_=std::string(victim)=="duplicate";''')

f='src/core/expert_tier_lookup.cpp'
files[f]=Path(__file__).with_name('victim.hpp').read_text().replace('#pragma once\n','')+'\n'+files[f]
sub('            const int v = core::policy::pick_victim(&ram_idx_[base], &stamp_[base], n_expert_, ids, k);', '''            int v = core::policy::pick_victim(&ram_idx_[base], &stamp_[base], n_expert_, ids, k);
            if(lab302_){
                lab302_require(v>=0 && v<384,16);
                const int start=1320+layer*24;
                const int d=lab313::duplicate(&ram_idx_[base],&res_[base],&stamp_[base],ids,k,start);
                if(lab313_first_ && d>=0){
                    lab313_changed_+=(d!=v);
                    v=d;
                }
                if(res_[base+v]>=0){
                    lab302_require(res_[base+v]>=start && res_[base+v]<start+24 && owner_[res_[base+v]]==v,17);
                    ++lab313_evicted_;
                }
                for(int j=0;j<k;++j) lab302_require(ids[j]!=v,18);
            }''')

f='src/core/expert_tier.cpp'
sub('        for(int l=0;l<40;++l) lab302_require(lab302_map(l,true,false),4);','''        int retained=0;
        for(int l=0;l<40;++l){
            lab302_require(lab302_map(l,true,false),4);
            for(int r=33;r<57;++r) retained+=pinned(l,ranked(l,r));
        }
        lab302_require(lab313_evicted_+retained==960 && lab313_changed_<=lab313_evicted_ &&
                       (lab313_first_ || !lab313_changed_),19);
        std::fprintf(stderr,"LAB313 mode=%s victim=%s evicted=%llu changed=%llu retained=%d\\n",
            lab302_cap_[0]==204?"uniform":"variable",lab313_first_?"duplicate":"stock",
            (unsigned long long)lab313_evicted_,(unsigned long long)lab313_changed_,retained);''')

out.mkdir(mode=0o700)
for name,text in files.items():
    dest=out/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('x') as stream: stream.write(text)
    print(hashlib.sha256(dest.read_bytes()).hexdigest(),name)
