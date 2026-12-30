"""T418 CPU-only private relink. First reproduce T416 exactly, then replace the tier map and peer bank suffix."""
import os,shutil,subprocess as sp,shlex,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build10 import sha,tree,need,base,change,bh,DEST,compile_one,flags
from matched13 import CANDIDATE,dual
stage=base/'T418'; prior=base/'T416/cpu-mxfp4-dual'; src=base/'T394'; wd=stage/'cpu'

def build():
    wd.mkdir(parents=True);build=src/'build'; ar='libexpert_tier.a'
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    for old,new in [(bh/'build/bh_gsq_device.o',base/'T407/dual/device.o'),(src/'global_peer.o',prior/'global_peer.o'),('libmodel_deepseek41.a',prior/'libmodel_deepseek41.a'),(ar,wd/ar)]:link[link.index(str(old))]=str(new)
    def emit(dest):
        link[link.index('-o')+1]=str(dest);sp.run(link,cwd=build,check=True);return sha(dest)
    shutil.copyfile(prior/ar,wd/ar);need(emit(wd/'control')==CANDIDATE,'T416 control link')
    need(sha(prior/'global_peer.cpp')=='9a5ffea26e4f0d87372d6be70edae18e86790d490e8b2f38afff66fcf5b362e1','peer drift')
    for name in ['bh_peer.hpp','loader10.inc','quarter.hpp']:shutil.copyfile(prior/name,wd/name)
    (wd/'global_peer.cpp').write_text(change((prior/'global_peer.cpp').read_text(),'hot=dir.ends_with("/T400/dual_hot");','hot=dir.ends_with("/mxfp4_hot");'))
    sp.run([*flags,'-include','atomic','-DP150_DUAL','-c','global_peer.cpp','-o','global_peer.o'],cwd=wd,check=True)
    link[link.index(str(prior/'global_peer.o'))]=str(wd/'global_peer.o')
    objs=[]
    for name,d in [('expert_tier.cpp','d458f273bffb88915c2970613fc8c488cb2977422c07c1357f9e2baaf59a147e'),('expert_tier_ram.cpp','f3cedb3fb2b085aca20b29017185ecefdb17ae78ce193dffc4f52bf97a1724f9')]:
        p=prior/name;need(sha(p)==d,'tier drift');s=p.read_text()
        if name=='expert_tier.cpp':
            s=change(s,'const int start=bh_->exclusive()?55:245;', '''if (!bh_->exclusive()) {err="T418 requires exclusive bank";return false;}
            constexpr int start=17;''')
        else:
            for a,b in [('homes_.ram+homes_.main<=55','homes_.ram+homes_.main<=17'),('r<55) || (r>=55+count','r<17) || (r>=17+count'),('RAM_ranks=%d:54,','RAM_ranks=%d:16,'),('first,55+count','first,17+count')]:s=change(s,a,b)
        (wd/name).write_text(s);objs.append(compile_one(build,lines,src/'src/src/core'/name,wd/name,wd))
    sp.run(['ar','rcs',wd/ar,*objs],check=True)
    template=DEST/'phase13'/dual;runtime=stage/dual
    need(sha(template/'bin/basalt')==CANDIDATE,'deployment changed');shutil.copytree(template,runtime,symlinks=True)
    exe=runtime/'bin/basalt';exe.unlink();pin=emit(exe)
    need(pin!=CANDIDATE and tree(runtime)=={**tree(template),'bin/basalt':pin},'candidate tree')
    print('PASS control',CANDIDATE,'candidate',pin)
if __name__=='__main__':os.umask(0o077);build()
