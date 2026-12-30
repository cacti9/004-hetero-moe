"""Private T434 native STQ build; uses only host compiler, archiver and linker. Never execute engine."""
import os,sys,shutil,subprocess as sp,shlex,json
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from build10 import need,sha,base,DEST,tree,bh
from screen18 import screen,stock
import tier18,tier18_lookup,ffn18
stage=base/'T434';wd=stage/'cpu';overlay=wd/'src';prior=base/'T416/cpu-speed2';peer=base/'T407/dual';src=base/'T392';build=src/'build';runtime=stage/'stq225-dual'
def main():
    os.umask(0o077);screen();wd.mkdir(parents=True,exist_ok=True)
    ar='libexpert_tier.a';lib='libmodel_deepseek41.a';tier=base/'T407/twin/ram2'/ar
    need(sha(tier)=='91ce5532d84c11caaa995416e8ad4aeaf5710cdfa8a029b0495e912d7dddd9e9' and sha(prior/lib)=='62d8bb45a8a6d4b5144c8979ed25efb58e2a47b5d8829ad09315e87adf2caa47','base archives')
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    shutil.copyfile(prior/lib,wd/lib);shutil.copyfile(tier,wd/ar)
    for old,new in [(bh/'build/bh_gsq_device.o',peer/'device.o'),(src/'global_peer.o',peer/'global_peer.o'),(lib,wd/lib),(ar,wd/ar)]:link[link.index(str(old))]=str(new)
    def emit(dest):
        link[link.index('-o')+1]=str(dest);sp.run(link,cwd=build,check=True);return sha(dest)
    control=emit(wd/'control');need(control=='43435c1ff2235c55f2b17f9654f74df4e7fe9a6744f0d3a37e315b767286a2f6','T416 control')
    orig=src/'src/src';model=Path('models/deepseek41');shutil.copytree(orig,overlay,dirs_exist_ok=True)
    shutil.copytree(prior/'src'/model,overlay/model,dirs_exist_ok=True)
    for f in ['T401/ram/expert_tier.cpp','T407/twin/ram2/expert_tier_ram.cpp']:shutil.copyfile(base/f,overlay/'core'/Path(f).name)
    need('constexpr int kMaxChunk = 8192;' in (overlay/model/'prefill_plan.hpp').read_text(),'chunk cap')
    changed=tier18.patch(overlay)+tier18_lookup.patch(overlay)+ffn18.patch(overlay);need(len(set(changed))==6,'overlay')
    for path in changed:
        rel=Path(path);line,=[v for v in lines if v.endswith(' -c '+str(orig/rel))];cmd=shlex.split(line);o=wd/(rel.name+'.o')
        cmd=cmd[:cmd.index('-MD')];cmd.insert(1,'-I'+str(overlay));need(cmd[0]=='/usr/bin/c++','host only')
        sp.run([*cmd,'-MD','-MF',str(o)+'.d','-c',overlay/rel,'-o',o],cwd=build,check=True)
        dest=wd/(ar if path.startswith('core/') else lib)
        if dest==wd/lib:need(str(overlay/model/'prefill_plan.hpp') in Path(str(o)+'.d').read_text(),'cap absent')
        need(sp.check_output(['ar','t',dest],text=True).splitlines().count(o.name)==1,'archive member')
        sp.run(['ar','rcs',dest,o],check=True);need(sp.check_output(['ar','p',dest,o.name])==o.read_bytes(),'member drift');print(path,flush=True)
    template=DEST/'phase13/speed2';shutil.copytree(template,runtime,symlinks=True);exe=runtime/'bin/basalt';exe.unlink();pin=emit(exe)
    need(tree(runtime)=={**tree(template),'bin/basalt':pin} and pin!=control,'runtime tree')
    info=dict(dual=pin,control=control,stock=stock,inputs={str(p):sha(p) for p in [here/f for f in ['build18.py','tier18.py','tier18_lookup.py','ffn18.py']]+[overlay/f for f in changed]+[peer/'device.o',peer/'global_peer.o',wd/ar,wd/lib]})
    with (stage/'build.json').open('x') as out:json.dump(info,out,sort_keys=True)
    print('PASS T434',pin,sha(stage/'build.json'))
if __name__=='__main__':main()
