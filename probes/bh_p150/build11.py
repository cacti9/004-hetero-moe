"""T408: reproduce ram2 from T407, then tighten only the startup placement guard."""
import os,sys,shlex,shutil,subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build10 import compile_one,change,base,bh,need,sha,DEST,tree
from install_p150 import FAST_PINS,FAST_AUDITS
stage=base/'T408';template=base/'T392';src=base/'T407/twin/ram2';dual=base/'T407/dual'

def main():
    os.umask(0o077)
    need(sha(base/'T407/audit/complete.json')==FAST_AUDITS['T407'],'T407 audit')
    build=template/'build';work=stage/'build';work.mkdir()
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    args=shlex.split(lines[-1])[2:-2];args.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    args[args.index(str(bh/'build/bh_gsq_device.o'))]=str(dual/'device.o')
    args[args.index(str(template/'global_peer.o'))]=str(dual/'global_peer.o')
    ar=work/'libexpert_tier.a';shutil.copyfile(src/ar.name,ar);args[args.index(ar.name)]=str(ar)
    name='expert_tier_ram.cpp';orig=template/'src/src/core'/name
    need(sha(src/name)=='47cae2bd38b2d1ffb02368787757993d5c0aeb9121d429f90280807a3cf87504','T407 tier source')
    def link(text,path):
        (work/name).write_text(text)
        obj=compile_one(build,lines,orig,work/name,work)
        sp.run(['ar','rcs',ar,obj],check=True)
        args[args.index('-o')+1]=str(path);sp.run(args,cwd=build,check=True)
        return sha(path)
    old=(src/name).read_text();control=link(old,work/'control')
    need(control==FAST_PINS['ram2']==sha(DEST/'ram2/bin/basalt'),'T407 ram2 control relink')
    # 141 = floor(39.5 GiB / 299151360); homes_.file still includes the 75 exclusive card ranks here.
    new=change(old,'if(hot && (homes_.main<=0 || homes_.main>55 || homes_.ram+homes_.main<=55 || homes_.file<75 || homes_.main+homes_.ram+homes_.file!=384 || !peers_.empty()))',
                   'if(!hot || s_.resident_budget!=42412802048ull || homes_.main!=30 || homes_.ram!=141 || homes_.file!=213 || !peers_.empty())')
    runtime=stage/'runtime';shutil.copytree(DEST/'ram2',runtime,symlinks=True)
    exe=runtime/'bin/basalt';exe.unlink();pin=link(new,exe)
    need(tree(runtime)=={**tree(DEST/'ram2'),'bin/basalt':pin} and pin!=control,'lite runtime')
    print('Control',control,'lite',pin)
if __name__=='__main__':main()
