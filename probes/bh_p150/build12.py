"""T411 CPU build. Match the deployed T407 dual control, then change only pack and geometry guards."""
import os,sys,shlex,shutil,subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build10 import compile_one,change,base,bh,need,sha,DEST,tree
from install_p150 import FAST_PINS,FAST_AUDITS,STOCK_SHA
from screen12 import screen,names,slot
stage=base/'T411';template=base/'T394';src=base/'T407/twin/iq2-dual';dual=base/'T407/dual'
MODE='mxfp4-dual';SOLO='mxfp4-stock'

def main():
    os.umask(0o077);screen();need(sha(base/'T407/audit/complete.json')==FAST_AUDITS['T407'],'writer qualification')
    build=template/'build';work=stage/'build';work.mkdir(parents=True)
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    args=shlex.split(lines[-1])[2:-2];args.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    args[args.index(str(bh/'build/bh_gsq_device.o'))]=str(dual/'device.o')
    args[args.index(str(template/'global_peer.o'))]=str(dual/'global_peer.o')
    ar=work/'libexpert_tier.a';shutil.copyfile(src/ar.name,ar);args[args.index(ar.name)]=str(ar)
    tier=base/'T401/iq2/expert_tier.cpp';ram=src/'expert_tier_ram.cpp'
    need(sha(tier)=='90e2650c3bf988998c4e5f8ff3eaf492a0b140df70a40aa6ad7cc08a4f4fef4a' and sha(ram)=='5f0b4a5c2a3ca0c29a94127c5a31dcffd0ef14637187dedfac83ea18f5b7b0f9','tier template')
    plan=template/'src/src/core/expert_tier_plan.cpp'
    need(sha(plan)=='6680c54fd116176ebc14a9bda2edb78e9b43d1b8ff43e7a0474a1fd4184ac231','IQ2 diagnostic guard')
    def link(a,b,c,path):
        objs=[]
        for p,text in [(tier,a),(ram,b),(plan,c)]:
            (work/p.name).write_text(text);orig=template/'src/src/core'/p.name
            objs.append(compile_one(build,lines,orig,work/p.name,work))
        sp.run(['ar','rcs',ar,*objs],check=True);args[args.index('-o')+1]=str(path);sp.run(args,cwd=build,check=True)
        return sha(path)
    a=tier.read_text();b=ram.read_text();c=plan.read_text();control=link(a,b,c,work/'control')
    need(control==FAST_PINS['iq2-dual'],'T407 dual control relink')
    a=change(a,'one_each_ram!=408545280',f'one_each_ram!={slot} || s_.resident_budget!=63887638528ull')
    a=change(a,'DeepSeek-V4.1-Flash-1214-UD-IQ2_XXS-IQ4NL.basalt',names[0])
    a=change(a,'el.clamp != 10.f','el.clamp != 10.f || el.gu_type != 39 || el.d_type != 39 || el.blob_bytes != 18800640')
    # Placement is dynamic: reserve, page cache and desktop VRAM can move a boundary. Verify exact matched geometry in the runner.
    b=change(b,'if(hot && (homes_.ram!=156 || homes_.main<=0 || homes_.main>55',
               'if(!hot || (homes_.ram<66 || homes_.ram>84 || homes_.main<2 || homes_.main>8')
    c=change(c,'if(hot!=1500 || conflicts','if(hot!=3000 || conflicts')
    for mode in (SOLO,MODE):
        runtime=stage/mode;shutil.copytree(DEST/'speed',runtime,symlinks=True);exe=runtime/'bin/basalt';exe.unlink()
        if mode==MODE:pin=link(a,b,c,exe)
        else:
            shutil.copyfile(base/'T041/bin/basalt',exe);exe.chmod(0o700);pin=STOCK_SHA
        need(tree(runtime)=={**tree(DEST/'speed'),'bin/basalt':pin} and pin!=control,'runtime')
        print('Control',control,mode,pin,flush=True)
if __name__=='__main__':main()
