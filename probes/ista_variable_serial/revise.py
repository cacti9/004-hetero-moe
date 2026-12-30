"""T310: additional direct-serial checks applied to an exact private T302 tree."""
from hashlib import sha256
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve(strict=True)
source = Path(sys.argv[2]).resolve(strict=True)
out = Path(sys.argv[3])
if any(out.resolve().is_relative_to(t) for t in (root,source)):
    raise ValueError('unsafe destination')
header='include/basalt/core/expert_tier.hpp'
tier='src/core/expert_tier'
entry='src/program/generate.cpp'
pins={header:'1f278d2f148e00a74f88c8f27f7c23ada62d3aabec12f0082bea5447f1771a2c',
      tier+'.cpp':'1375eaff7d6fea3ceb81287fa332ed83c9dba71a94785c6e372b96ec7238dca5',
      tier+'_ram.cpp':'4bbfce44c23da690247c5c6f671871625e1636bd3a86358acd6ec13e5f4dcf3c',
      tier+'_lookup.cpp':'7a5571e03bdd614446e9c266bd39770ecf0921f723b2a12e0c67f0d69a19debe',
      tier+'_plan.cpp':'e4edb5bb8aff9aa872d48a1e3d54b8ec443fff32080176a0192cb8453dbbb4e9',
      'src/core/lab302_caps.hpp':'68d713b58bbc98af4a709c1415c9323b0faa15e754bda91575e60e2a5621851a',
      entry:'7ec69238f3cdaf862e8b6297ec9f8f8401a6447b5c315bad3731c89af6600daf'}
files={}
for name,sha in pins.items():
    data=((root if name==entry else source)/name).read_bytes()
    if sha256(data).hexdigest()!=sha: raise ValueError(name)
    files[name]=data.decode()

def sub(old,new):
    if files[f].count(old)!=1: raise ValueError((f,old))
    files[f]=files[f].replace(old,new)

def after(old,new):sub(old,old+'\n'+new)

f=header
after('#include <atomic>', '#include <thread>')
after('    bool lab302_ = false, lab302_attached_ = false;', '''    std::thread::id lab310_owner_{};
    uint64_t lab310_ready_bytes_=0, lab310_ready_blobs_=0;
    bool lab310_wait_=false;''')

f=tier+'_ram.cpp'
sub('    lab302_attached_=true;', '''    lab310_owner_=std::this_thread::get_id();
    lab302_attached_=true;''')
sub('s_.route_tail_skip ||','s_.route_tail_skip || s_.route_prior!=0.0f ||')

f=tier+'_lookup.cpp'
sub('lab302_require(lab302_attached_ && layer>=0 && layer<40 && k>0 && k<=kMaxK && ids && reads_.is_open(),5);', '''lab302_require(lab302_attached_ && std::this_thread::get_id()==lab310_owner_,12);
        lab302_require(!cpu_batch_active_ && !reads_.busy() && !lab310_wait_ &&
                       lab302_visits_<415*40 && layer==int(lab302_visits_%40) && k==6 && ids && reads_.is_open(),5);''')
after('        ++lab302_active_;','        lab310_wait_=true;')
sub('    if (reads_.wait(err)) return true;','''    if (reads_.wait(err)) {
        if(lab302_ && lab310_wait_){
            lab302_require(std::this_thread::get_id()==lab310_owner_ && !reads_.busy() && !cpu_batch_active_,13);
            for(size_t j=0;j<blobs_.size();++j){
                const auto& b=blobs_[j];
                lab302_require(b.state==&read_states_[j] && b.state->load(std::memory_order_acquire)==FileReads::State::Ready,14);
                ++lab310_ready_blobs_; lab310_ready_bytes_+=b.bytes;
            }
            lab310_wait_=false;
        }
        return true;
    }''')

f=tier+'.cpp'
after('program::ExpertSpill ExpertTier::spill() const {','''    if(lab302_){
        int64_t file=0; uint64_t bytes=0;
        for(int l=0;l<40;++l){
            const int n=351-lab302_cap_[l];
            file+=n; bytes+=uint64_t(n)*s_.layers[l].blob_bytes;
        }
        return {file,15360,bytes};
    }''')
sub('lab302_require(read_err.empty() && !reads_.busy() && lab302_groups_==uint64_t(read_),3);','''lab302_require(std::this_thread::get_id()==lab310_owner_ && !cpu_batch_active_ && !lab310_wait_ &&
            read_err.empty() && !reads_.busy() && lab302_groups_==uint64_t(read_) && lab302_visits_==415*40 &&
            lab310_ready_blobs_==lab302_groups_ && lab310_ready_bytes_==lab302_bytes_ && !promoted_ && !fetched_ && !dropped_,3);''')
sub('LAB302 settled visits=%llu active=%llu groups=%llu bytes=%llu route=', 'LAB310 settled visits=%llu active=%llu submitted_ready_blobs=%llu logical_bytes=%llu route=')
for stream in ('copy_stream_', 'out_stream_', 'fetch_stream_'):
    sub(f'    if ({stream}) cudaStreamSynchronize({stream});',f'''    if ({stream}) {{
        const auto status=cudaStreamSynchronize({stream});
        if(lab302_attached_) lab302_require(status==cudaSuccess,15);
    }}''')

f=entry
files[f]='#include <cstdio>\n#include <cstdlib>\n'+files[f]
sub('    return basalt::core::start_exit_code(basalt::program::generate::run(argc, argv));','''    const int exit_code=basalt::core::start_exit_code(basalt::program::generate::run(argc, argv));
    if(!exit_code && std::getenv("LAB302_CAPS")) std::fprintf(stderr,"LAB310 cli_return=0\\n");
    return exit_code;''')

out.mkdir(mode=0o700)
for name,text in files.items():
    dest=out/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('x') as stream: stream.write(text)
    print(sha256(dest.read_bytes()).hexdigest(),name)
