"""T449 host-only build. Relink each installed baseline, then replace just the peer and merge consumers."""
import json,os,shlex,shutil,subprocess as sp,sys
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import build22 as b, tile13, p150_service as svc
from build22 import src,build,peer,bh,sha,need,tree,DEST,change
from build10 import flags,base
T=base/'T449';model=Path('models/deepseek41');lib='libmodel_deepseek41.a';tier='libexpert_tier.a'
STQ='stq225-dual';IQ='speed2';modes=(STQ,IQ)
files=['prefill_ffn.cpp','prefill_ffn_ahead.cpp','merge_check.hpp','ops_kernels_routed.cpp']
pins=['e8a18a873cfde714f0a9d32875ff5f238c0726fb6be39348683aa27f08541c65','0d3c08ebac73a158a76fa04b46c6dd816c968d0ced423331514deff48b5f0e40','161c55c5bfcbdb91edc8462422064fe48e1d8d4f4c10f1e9f6d7ffb19c3d2dce','45fa682ccee63a7aab3ec77609c179478f50b7258cfc2c578b4a842fb7fde2d1']

def patched(root):
    need(sha(here/'tile13.py')=='d4238a4b1fca045aea97b54926e88e156ca42b5d5fae243e5d25c0a2c10d355b' and sha(peer/'global_peer.cpp')=='f446a4acd67fa83f5113c97b394710cdd745762d7164c36a41e428a36ce87bdb','tile inputs')
    need([sha(root/f) for f in files]==pins and 'constexpr int kMaxChunk = 8192;' in (root/'prefill_plan.hpp').read_text(),'model inputs')
    ff,ah,merge,ops=[(root/f).read_text() for f in files];old=(peer/'global_peer.cpp').read_text()
    ff,pp=tile13.patch(ff,old);merge,ah=tile13.patch_aux(merge,ah)
    ff=change(ff,'if (T>16384)', 'if (T>8192)');pp=change(pp,'if(pf && t>16384)', 'if(pf && t>8192)')
    merge=tile13._replace(merge,'t<=16384','t<=8192',2);ah=tile13._replace(ah,'layer_tokens_.at(l)<=16384','layer_tokens_.at(l)<=8192',2)
    need(pp.split('int BhP150Peer::start')[1]==old.split('int BhP150Peer::start')[1],'physical submit')
    return dict(zip(files,[ff,ah,merge,ops])),pp

def make(mode):
    need(mode in modes,'mode');stq=mode==STQ;wd=T/('cpu-'+mode);d=wd/'src'/model;d.mkdir(parents=True)
    exe,pack,guard=svc.artifacts(mode,262144);guard();orig=exe.parents[1];pin=sha(exe)
    need(orig==DEST/('phase22' if stq else 'phase13')/mode and pin==(svc.stripe.PIN if stq else svc.CAP_PINS[IQ]),'wrong original')
    root=(b.prior if stq else b.old.prior)/'src';archive=(b.wd if stq else b.old.prior)/lib
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines();link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    for old,new in [(bh/'build/bh_gsq_device.o',peer/'device.o'),(src/'global_peer.o',peer/'global_peer.o'),(tier,(b.prior if stq else base/'T407/twin/ram2')/tier),(lib,wd/lib)]:link[link.index(str(old))]=str(new)
    shutil.copyfile(archive,wd/lib)
    if stq:
        need(sha(b.disk.T/'build.json')=='79fb1480285d62272efb0d91e7bfcbd152a869d4826d94d39eec5954c06e2e70','T447')
        need(all(sha(Path(p))==v for p,v in json.loads((b.disk.T/'build.json').read_bytes())['inputs'].items()),'stripe drift')
        for ar in ('libcore.a','libplatform.a'):link[link.index(ar)]=str(b.wd/ar)
    def emit(out):
        link[link.index('-o')+1]=str(out);sp.run(link,cwd=build,check=True);return sha(out)
    need(emit(wd/'control')==pin,'baseline link');print(mode,'baseline exact',pin,flush=True)
    replacements,pp=patched(root/model)
    if stq:
        f=b.wd/'prefill_ffn_stq.cpp';need(sha(f)=='9702c648aca04b7cf829b27988cfe68ddf08f258408c46fa7867e56c58475391','STQ prompt')
        s=change(f.read_text(),'rows <= 2048','rows <= prefillp::kMaxChunk');s=change(s,'Long chunks must retain their local backing and ordinary read-ahead.','All planned chunks tile BH; retain the file fallback beyond the cap.')
        need(s.count('stripe22::prompt(')==1,'striped prompt');replacements[f.name]=s
    for name,txt in replacements.items():(d/name).write_text(txt)
    for name in ['bh_peer.hpp','loader10.inc','quarter.hpp']:shutil.copyfile(peer/name,wd/name)
    (wd/'global_peer.cpp').write_text(pp);sp.run([*flags,'-include','atomic','-DP150_DUAL','-c','global_peer.cpp','-o','global_peer.o'],cwd=wd,check=True)
    link[link.index(str(peer/'global_peer.o'))]=str(wd/'global_peer.o')
    for name in replacements:
        if not name.endswith('.cpp'):continue
        line,=[v for v in lines if v.endswith(' -c '+str(src/'src/src'/model/name))];cmd=shlex.split(line);cmd=cmd[:cmd.index('-MD')];need(cmd[0]=='/usr/bin/c++','host compiler')
        cmd[1:1]=['-I'+str(wd/'src'),'-I'+str(root),'-I'+str(root/model)]
        if stq and name=='prefill_ffn_stq.cpp':cmd+=['-I'+str(b.wd),'-include',str(here/'stripe22.hpp')]
        obj=wd/(name+'.o');dep=wd/(name+'.d');sp.run([*cmd,'-MD','-MF',dep,'-c',d/name,'-o',obj],cwd=build,check=True)
        inc=dep.read_text();need(str(d/'merge_check.hpp') in inc and str(root/model/'prefill_plan.hpp') in inc,'headers')
        need(sp.check_output(['ar','t',wd/lib],text=True).splitlines().count(obj.name)==1,'member');sp.run(['ar','rcs',wd/lib,obj],check=True)
        need(sp.check_output(['ar','p',wd/lib,obj.name])==obj.read_bytes(),'archive drift')
    runtime=T/mode;shutil.copytree(orig,runtime,symlinks=True,ignore=lambda folder,names:['basalt'] if Path(folder)==orig/'bin' else [])
    result=emit(runtime/'bin/basalt');guard();need(result!=pin and tree(runtime)=={**tree(orig),'bin/basalt':result},'candidate tree')
    paths=[Path(__file__),wd/'global_peer.cpp',wd/'global_peer.o',wd/lib,archive,peer/'device.o',*[d/n for n in replacements]]
    b.disk.write(dict(mode=mode,control=pin,elf=result,inputs={str(p):sha(p) for p in paths}),wd/'build.json');print('PASS',mode,result,flush=True)

if __name__=='__main__':
    os.umask(0o077)
    for mode in sys.argv[1:] or modes:make(mode)
