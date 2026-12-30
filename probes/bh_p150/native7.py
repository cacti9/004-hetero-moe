"""Generate a private T394 IQ2-only T003 overlay, derived from T392. No changes to stock."""
import os,sys,subprocess as sp,shutil,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import iq2
from home7 import edit,base,lab,here,digest
old=base/'T392';out=base/'T394'
verify=r'''bool ExpertTier::grow_finish() {
    if (!finish_bulk()) return false;
    if (bh_ && bh_->exclusive() && std::getenv("BH_VERIFY") && ext_per_layer_>0) {
        int gpu=0,hot=0,conflicts=0;
        for(int l=0;l<n_layers_;++l) for(int r=0;r<n_expert_;++r) {
            const int e=ranked(l,r), j=l*n_expert_+e, slot=res_[j];
            const bool owned=bh_->owns(l,e);
            hot+=owned;
            if(owned && (slot>=0 || ram_idx_[j]>=0)) ++conflicts;
            if(slot>=0) {
                ++gpu;
                if(size_t(slot)>=owner_.size() || owner_[slot]!=e || (token_==0 && r>=per_layer_+ext_per_layer_)) ++conflicts;
            }
        }
        std::fprintf(stderr,"BH occupancy step=%lld gpu=%d slots=%zu hot=%d conflicts=%d\n",(long long)token_,gpu,owner_.size(),hot,conflicts);
        if(hot!=1500 || conflicts || (!token_ && size_t(gpu)!=owner_.size())) return false;
    }
    return true;
}'''
def build():
    iq2.precheck();sp.run(['sha256sum','-c','--quiet',old/'start.sha256'],cwd=lab,check=True)
    out.mkdir(mode=0o700);shutil.copytree(old/'src',out/'src',symlinks=True)
    for f in ('link.sh','global_peer.o'):shutil.copyfile(old/f,out/f)
    edit(out/'src/cmake/programs.cmake',('T392/global_peer.o','T394/global_peer.o'))
    c=out/'src/src/core';edit(c/'expert_tier.cpp',('DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt',iq2.name),('s_.route_tail_skip || s_.route_prior || s_.gpus.cards.size() != 1 || any_per_expert ||','s_.route_tail_skip || s_.route_prior || s_.gpus.cards.size() != 1 || any_per_expert || one_each_ram!=408545280 ||'))
    edit(c/'expert_tier_ram.cpp',('homes_.main<=0 || homes_.main>55','homes_.ram!=156 || homes_.main<=0 || homes_.main>55'))
    edit(c/'expert_tier_plan.cpp',('bool ExpertTier::grow_finish() { return finish_bulk(); }',verify))

def audit():
    src=base/'T388';sp.run(['sha256sum','-c','--quiet',src/'start.sha256'],check=True,cwd=lab)
    for f in ('serve.py','requalify.py','run.py','engine_a_guard.py'):shutil.copyfile(src/f,out/f)
    shutil.copyfile(here/'iq2.py',out/'iq2.py');shutil.copyfile(here/'guard7.py',out/'guard7.py')
    with (out/'guard7.py').open('a') as f:print('PIN =',repr(digest(iq2.work/'receipt.json')),file=f)
    budget=lab/'scripts/ista_budget_guard.py';iq2.need(digest(budget)=='127bc21b374eb9988c6b3e55242acdbdf3292a119be51f59a50b9972978cdf49')
    s=budget.read_text();s=s[:s.index('def pack_id():')]+'''import guard7
config.PACK=guard7.pack
pack_id=guard7.pack_id

'''+s[s.index('def bootstrap(flags):'):]
    s=s[:s.index('    receipt=')]+'''    guard7.sections(flags)
'''+s[s.index("    require(Path('/proc/sys/kernel/random/boot_id')"):]
    p=out/'budget7.py';p.write_text(s)
    edit(p,('parents[1]','parents[2]'),('(30|31)',r'(\d+)'),('299151360','408545280'),('(ram == limit or (limit == 222 and 210 <= ram < limit))','ram == limit == 156'),('50 <= slots <= 60','8 <= primary < slots <= 49'),("    require(stock.args == flags", "    require(stock.args[2]==str(LAB/'.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'),'stock argv')\n    stock.args[2]=str(config.PACK)\n    require(stock.args == flags"))
    edit(out/'engine_a_guard.py',('import ista_budget_guard as g','import guard7\nimport budget7 as g'),('from ista_budget_guard import','from budget7 import'),('import ista_pilot_guard as pilot','import ista_pilot_guard as pilot\npilot.guard=g'),('50<=n<=60','23<=n<=49'),("(192 if BUDGET=='53.50' else 213)",'156'),("opts=g.config.plan('a1')","opts=g.config.plan('a1'); opts['pack_sha256_receipt']=guard7.iq2.sha"))
    p=out/'serve.py';s=p.read_text().replace('T388','T394').replace('labserve388','labserve394').replace('basalt388','basalt394').replace(digest(src/'bin/basalt'),digest(out/'bin/basalt')).replace("lab/'.scratch/T050/download.lock'","lab/'.scratch/T393/download.lock'")
    s=s[:s.index('        homes=re.findall')]+'''        homes=a.guard7.homes(text,result['log']['tier'],verify=True)
'''+s[s.index('        exp,='):];p.write_text(s)
    with (out/'start.sha256').open('x') as f:
        for p in [*sorted(out.glob('*.py')),out/'bin/basalt',out/'linked.sha256',*sorted((out/'src/src/core').glob('expert_tier*.cpp')),iq2.work/'receipt.json',here/'native7.py']:
            print(digest(p),p.relative_to(lab),file=f)
if __name__=='__main__':
    os.umask(0o077);{'build':build,'audit':audit}[sys.argv[1]]()
