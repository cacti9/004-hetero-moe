"""Generate an isolated card-0-only build with the T373 bank spread over 40 layers."""
from pathlib import Path
import hashlib,os,shutil,subprocess as sp,sys
here=Path(__file__).resolve().parent; lab=here.parents[1]; out=lab/'.scratch/T382'
bh=lab/'.scratch/T368/bh-gsq-tp4'; src=out/'src'; ds=src/'src/models/deepseek41'
def change(s,a,b,n=1):
    if s.count(a)!=n:raise ValueError((a,s.count(a)))
    return s.replace(a,b)
def emit(path,s):
    if path.suffix=='.py':compile(s,str(path),'exec')
    if not path.exists() or path.read_text()!=s:path.write_text(s)
def execute(name,s):exec(compile(s,name,'exec'),dict(__file__=str(here/name)))
def peer():
    out.mkdir(exist_ok=True)
    if (out/'linked.sha256').exists():raise RuntimeError('sealed')
    q=(here/'quarter.hpp').read_text().replace('#include <algorithm>','#include <algorithm>\n#include <chrono>')
    q=change(q,'namespace p150 {','namespace p150 {\ninline thread_local double write_seconds=0;')
    q=change(q,'        dev.write_expert_slot(pool,slot*4+q,g.data(),d.data());','''        auto start=std::chrono::steady_clock::now();
        dev.write_expert_slot(pool,slot*4+q,g.data(),d.data());
        write_seconds+=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();''')
    emit(out/'quarter.hpp',q)
    p=(here/'bh_peer.cpp').read_text(); assert hashlib.sha256(p.encode()).hexdigest()=='f4db4a3586b4c221cf276636723932259cc10a9beaf4705b797151fa09e20ddb'
    p=p[:p.index('        for(int c=0;c<2;c++)')]+(here/'global_load.inc').read_text()+p[p.index('        std::fprintf(stderr,"BH loaded'):]
    p=change(p,'    int width;', '    static constexpr int first(int l) { return (75*l+1)/2; }\n    int width;')
    p=change(p,'((layer%20)*width+r)','(first(layer)+r)')
    p=change(p,'s->layer/20','0');p=change(p,'layer/20','0',3);p=change(p,'s->cards[l/20]','s->cards[0]')
    # T003's biased selection can pick an unbiased score rounded to zero by
    # logf(1+expf(x)). Preserve the pair and zero coefficient in the weighted ABI.
    p=change(p,'w[i]>0,"bad BH route");','''w[i]>=0,"bad BH route");
        if(w[i]==0 && std::getenv("BH_VERIFY")) {
            static thread_local int logged=0;
            if(logged++<5) std::fprintf(stderr,"BH zero coefficient L=%d t=%d e=%d pf=%d\\\\n",l,i/R,e,int(pf));
        }''')
    emit(out/'global_peer.cpp',p)
    sp.run(['g++','-std=gnu++20','-O3','-march=x86-64-v4','-ffp-contract=off','-I'+str(here),'-I'+str(bh/'src'),'-I'+str(bh/'build'),'-c','global_peer.cpp','-o','global_peer.o'],cwd=out,check=True)
def prepare():
    peer()
    s=(here/'overlay.py').read_text().replace('T376','T382')
    s=change(s,"'bh_gsq_quant','bh_peer'])","'bh_gsq_quant'])+' '+str(lab/'global_peer.o')")
    s=change(s,'layer >= 20','layer >= 40')
    s=change(s,'if (bh_->expert(l, r) != ranked(l, r + 245))','if (bh_->expert(l, r) != ranked(l, r + 245) || bh_->owns(l,ranked(l,r+245)) != (r < 38-(l&1)))')
    execute('overlay.py',s)
    # Reuse T377 host FMA checks, not its split prefill path.
    s=(here/'extend.py').read_text().replace('T376','T382')
    s=s[:s.index("('T > 2048 || g_.n_used'")]+'''('il >= 20 || T <= 0','il >= 40 || T <= 0'),
      ('if (accepted > 0) bh->finish(xy.data());','if (accepted > 0) bh->finish(xy.data());\\n        if (accepted > 0 && bhcheck::enabled()) bh_reference_ = xy;'),'''+s[s.index("check('share.peer_acc')"):]
    execute('extend.py',change(s,'il == 19 || il == 20','il == 19 || il == 20 || il == 39'))
    f=ds/'merge_check.hpp';s=f.read_text()
    s=change(s,'peer->owns(layer,','(!pf || t<=2048) && peer->owns(layer,',2)
    s=change(s,'count[7][2]','count[7][40][2]')
    s=change(s,'(hit || layer==20) && count[t][hit]++<2','(layer==0 || layer==19 || layer==20 || layer==39) && count[t][layer][hit]++<2')
    emit(f,s)
    emit(out/'link.sh',change((here/'link.sh').read_text(),'cd "$(dirname "$0")/../../.scratch/T376"','cd "$(dirname "$0")"'))
    shutil.copyfile(here/'run.py',out/'run.py')

def dup():
    if (out/'linked.sha256').exists():raise RuntimeError('sealed')
    sp.run(['patch','-p1','--batch','--forward','--fuzz=0','-i',here/'duplicate.patch'],cwd=src,check=True)
if __name__=='__main__':
    os.umask(0o077);os.chdir(lab)
    {'prepare':prepare,'dup':dup,'peer':peer}[sys.argv[1]]()
