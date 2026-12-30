"""Hybrid2 private CPU compilation, never initializes CUDA or the accelerator."""
import os,shutil,subprocess as sp,shlex,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build10 import need,sha,base,DEST,tree,change,flags,bh,compile_one
import homes15,prompt15,decode15
stage=base/'T420'; wd=stage/'cpu'; prior=base/'T416/cpu-speed2'; peer=base/'T407/dual';src=base/'T392'; build=src/'build';runtime=stage/'hybrid2'

def main():
    wd.mkdir(exist_ok=True,parents=True);homes15.header(wd)
    ar='libexpert_tier.a';lib='libmodel_deepseek41.a';tier=base/'T407/twin/ram2'/ar
    need(sha(tier)=='91ce5532d84c11caaa995416e8ad4aeaf5710cdfa8a029b0495e912d7dddd9e9' and sha(prior/lib)=='62d8bb45a8a6d4b5144c8979ed25efb58e2a47b5d8829ad09315e87adf2caa47','T416 archives')
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    shutil.copyfile(prior/lib,wd/lib);shutil.copyfile(tier,wd/ar)
    for old,new in [(bh/'build/bh_gsq_device.o',peer/'device.o'),(src/'global_peer.o',peer/'global_peer.o'),(lib,wd/lib),(ar,wd/ar)]:link[link.index(str(old))]=str(new)
    def emit(dest):
        link[link.index('-o')+1]=str(dest);sp.run(link,cwd=build,check=True);return sha(dest)
    need(emit(wd/'control')=='43435c1ff2235c55f2b17f9654f74df4e7fe9a6744f0d3a37e315b767286a2f6','T416 speed2 control')
    need(sha(peer/'global_peer.cpp')=='f446a4acd67fa83f5113c97b394710cdd745762d7164c36a41e428a36ce87bdb','peer drift')
    for name in ['bh_peer.hpp','loader10.inc','quarter.hpp']:shutil.copyfile(peer/name,wd/name)
    (wd/'global_peer.cpp').write_text(change((peer/'global_peer.cpp').read_text(),'hot=dir.ends_with("/T400/dual_hot");','hot=dir.ends_with("/mxfp4_hot");'))
    sp.run([*flags,'-include','atomic','-DP150_DUAL','-c','global_peer.cpp','-o','global_peer.o'],cwd=wd,check=True)
    link[link.index(str(peer/'global_peer.o'))]=str(wd/'global_peer.o')
    objs=[]
    for name,text in homes15.core().items():
        p=wd/name;p.write_text('#include "hy15.hpp"\n'+text);objs.append(compile_one(build,lines,src/'src/src/core'/name,p,wd))
    sp.run(['ar','rcs',wd/ar,*objs],check=True)
    model=Path('models/deepseek41');overlay=wd/'src';orig=src/'src/src'/model;d=overlay/model
    shutil.copytree(prior/'src'/model,d,dirs_exist_ok=True)
    routed=d/'ops_kernels_routed.cpp';internal=d/'ops_kernels_internal.hpp';prompt=d/'prefill_ffn.cpp'
    r,i=decode15.patch(routed.read_text(),internal.read_text());routed.write_text(r);internal.write_text(i);prompt.write_text(prompt15.patch(prompt.read_text()))
    need('constexpr int kMaxChunk = 8192;' in (d/'prefill_plan.hpp').read_text(),'chunk cap')
    files={p.name[:-4] for p in prior.glob('*.o.d') if 'ops_kernels_internal.hpp' in p.read_text()}
    need(files=={'ops_kernels.cpp','ops_kernels_attn.cpp','ops_kernels_routed.cpp'},'CardScratch consumers')
    objs=[]
    for file in sorted(files|{prompt.name}):
        line,=[v for v in lines if v.endswith(' -c '+str(orig/file))];cmd=shlex.split(line);o=wd/(file+'.o')
        cmd=cmd[:cmd.index('-MD')];cmd.insert(1,'-I'+str(overlay));need(cmd[0]=='/usr/bin/c++','host builds only')
        sp.run([*cmd,'-include',wd/'hy15.hpp','-MD','-MF',str(o)+'.d','-c',d/file,'-o',o],cwd=build,check=True)
        inc=Path(str(o)+'.d').read_text();need(str(d/'prefill_plan.hpp') in inc and (file==prompt.name or str(internal) in inc),'overlay missing')
        objs.append(o);print(file,flush=True)
    sp.run(['ar','rcs',wd/lib,*objs],check=True)
    template=DEST/'phase13/speed2';shutil.copytree(template,runtime,symlinks=True);exe=runtime/'bin/basalt';exe.unlink();pin=emit(exe)
    need(tree(runtime)=={**tree(template),'bin/basalt':pin},'tree');print('PASS hybrid2',pin)
if __name__=='__main__':os.umask(0o077);main()
