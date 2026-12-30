"""Offline: link a private T434 diagnostic; never run the inference engine."""
import json,os,shlex,shutil,subprocess as sp,sys
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from build10 import base,bh,flags,change,sha,tree,need,DEST
from build18 import peer,src,build,wd as archives
import p150_stq as stq
stage=base/'T440';wd=stage/'cpu';runtime=stage/stq.DUAL
firmware=bh/'build/brisc_bh_gsq.bin'

def provenance():
    need(sha(firmware)=='e3f8cdd5c1c7809e1a2498f3d0c919abc28b451f1ef8bbc2a70fc3d31af1d556','firmware')
    fw=firmware.read_bytes()
    for mode in ['speed2','ram2','ram2-lite','hybrid2','mxfp4-dual',stq.DUAL]:
        import p150_service as svc
        exe,_,guard=svc.artifacts(mode,262144);guard()
        image=exe.read_bytes();need(image.count(fw)==1,'embedded firmware '+mode)
        print(mode,sha(exe),image.index(fw))

def make():
    wd.mkdir(mode=0o700)
    need(sha(peer/'device.cpp')=='90efd399d9697076d07e8a3b8b4c786079cb19c6e227f8f7e0bd81de1fb72cbb' and sha(peer/'global_peer.cpp')=='f446a4acd67fa83f5113c97b394710cdd745762d7164c36a41e428a36ce87bdb','T407')
    for name in ('bh_peer.hpp','quarter.hpp','loader10.inc'):shutil.copyfile(peer/name,wd/name)
    line=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()[-1]
    link=shlex.split(line)[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    lib='libmodel_deepseek41.a';ar='libexpert_tier.a'
    for before,after in [(bh/'build/bh_gsq_device.o',peer/'device.o'),(src/'global_peer.o',peer/'global_peer.o'),(lib,archives/lib),(ar,archives/ar)]:link[link.index(str(before))]=str(after)
    def emit(path):
        link[link.index('-o')+1]=str(path);sp.run(link,cwd=build,check=True);return sha(path)
    control=emit(wd/'baseline');need(control==stq.PINS[stq.DUAL],'not T434')
    opts=[*flags,'-include','atomic','-DP150_DUAL',f'-DDIR19="{stage}"']
    def compile_obj(stem):
        sp.run([*opts,'-c',stem+'.cpp','-o',stem+'.o'],cwd=wd,check=True)
    # Verify unmodified device and peer sources + current toolchain reproduce the serving ELF.
    for name in ('device','global_peer'):
        shutil.copyfile(peer/(name+'.cpp'),wd/(name+'.cpp'));compile_obj(name)
        obj=name+'.o';link[link.index(str(peer/obj))]=str(wd/obj)
    need(emit(wd/'rebuilt')==control,'source closure mismatch')
    device=(peer/'device.cpp').read_text()
    device=change(device,'namespace bh_gsq {','thread_local uint32_t seq19=0;\nnamespace bh_gsq {')
    for fn,inc in [('void run_moe_layer_dispatch(', '++fast_seq;'),
                   ('void BlackholeDevice::exec_prefill_moe_layer_bf16(', '++impl_->fast_seq;')]:
        i=device.index('const uint32_t seq = '+inc,device.index(fn))
        i=device.index(';',i)+1
        device=device[:i]+' seq19=seq;'+device[i:]
    (wd/'device.cpp').write_text(device)
    source='#include "diag19.hpp"\n'+(peer/'global_peer.cpp').read_text()
    source=change(source,'    void execute() {','#include "observe19.inc"\n    void execute() {')
    source=change(source,'stat.pairs+=pairs; stat.calls++;','stat.pairs+=pairs; stat.calls++;\n        observe19(seq19);')
    (wd/'global_peer.cpp').write_text(source)
    for name in ('device','global_peer'):compile_obj(name)
    template=DEST/stq.DUAL
    shutil.copytree(template,runtime,symlinks=True,ignore=lambda root,names:['basalt'] if Path(root)==template/'bin' else [])
    pin=emit(runtime/'bin/basalt');need(pin!=control and tree(runtime)=={**tree(template),'bin/basalt':pin},'private runtime')
    sp.run([*opts,'-I'+str(wd),here/'replay19.cpp','global_peer.o','device.o',bh/'build/bh_gsq_quant.o','-pthread','-o',wd/'replay'],cwd=wd,check=True)
    inputs=[here/f for f in ('build19.py','diag19.hpp','observe19.inc','replay19.cpp')]+[wd/f for f in ('device.cpp','global_peer.cpp','replay')]
    result=dict(control=control,diagnostic=pin,firmware=sha(firmware),sources={str(p):sha(p) for p in inputs})
    with (stage/'build.json').open('x') as f:json.dump(result,f,sort_keys=True)
    print('PASS',pin,sha(stage/'build.json'))

if __name__=='__main__':
    os.umask(0o077);stage.mkdir(exist_ok=True);provenance();make()
