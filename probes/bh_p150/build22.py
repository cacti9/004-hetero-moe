"""Build a separate STQ runtime. The baseline must relink exactly before any I/O patch."""
import json, os, shlex, shutil, subprocess as sp, sys
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import stripe22 as disk, build18 as old, build16
from build18 import build, peer, bh, wd as prior, src, sha, need, tree, DEST
from build16 import change
wd=disk.T/'cpu'; template=DEST/'stq225-dual';runtime=disk.T/template.name
control=disk.svc.stq.PINS[template.name]; exe=runtime/'bin/basalt'

def patch_core(s):
    s=change(s,'    fd_ = fd;', '''    if (path!=stripe22::source || !stripe22::files().same(fd)) { err="invalid STQ22 descriptors"; return false; }
    fd_ = fd;''')
    s=change(s,'    if (direct_.open(path, why, kReaders, mapped_elsewhere)) {','    if (direct_.open(path, why, kReaders, mapped_elsewhere) && direct_.bypasses_cache()) {')
    s=change(s,'        basalt::log::warn("basalt", "file experts read through the file cache: %s", why.c_str());','        err="STQ22 direct open: "+why; return false;')
    s=change(s,'        thread_.join();','        thread_.join();\n        stripe22::files().report();')
    s=change(s,'direct_.is_open() ? read_direct(batch_) : read_buffered(batch_)','direct_.is_open() && read_direct(batch_)')
    start=s.index('        const uint64_t end = b.off + b.bytes;');end=s.index('            ++progress[i].pending;',start)
    s=s[:start]+'''        if (!stripe22::valid(b.off,b.bytes)) return false;
        const uint64_t end=b.off+b.bytes;
        for (uint64_t at=b.off; at<end;) {
            const auto [physical,available]=stripe22::segment(at,end-at);
            const uint64_t skip=physical%kAlign;
            const uint64_t n=std::min(available,kPiece-skip);
            if (!n) return false;
            uint8_t* dst=b.dst+(at-b.off);
            const uint64_t span=(skip+n+kAlign-1)/kAlign*kAlign;
            const bool direct=!skip && span==n && uintptr_t(dst)%kAlign==0;
            pieces_.push_back({physical-skip,uint32_t(span),uint32_t(skip),uint32_t(n),dst,direct,i});
            at+=n;
'''+s[end:]
    s=change(s,'landed(p, platform::pread_all(fd_, p.dst, p.copy, p.at + p.skip));','landed(p, false);')
    s=change(s,'done[c].bytes >= p.skip + p.copy','done[c].bytes == p.length')
    return change(s,'direct_.submit(pc.at, into','direct_.submit(stripe22::account(pc.at,pc.length,0), into')

def header(rows):
    text='constexpr Record records[]={\n'
    for i,(off,n,pos) in enumerate(rows):text+=f'{{{off}ull,{pos}ull'+('|odd_bit' if i%2 else '')+'},\n'
    text+=' {end,0}};\n'
    for prefix,p in [('source',disk.source),('odd',disk.data)]:
        st=p.stat();text+=f'constexpr uint64_t {prefix}_ino={st.st_ino}ull,{prefix}_ctime={st.st_ctime_ns}ull;\n'
    text+=f'constexpr const char* source="{disk.source}";\nconstexpr const char* stripe="{disk.data}";\n'
    (wd/'layout22.inc').write_text(text)

def make():
    os.umask(0o077);guard=disk.sealed();wd.mkdir(exist_ok=True);header(disk.records());guard()
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    lib='libmodel_deepseek41.a';tier='libexpert_tier.a';core='libcore.a';platform='libplatform.a'
    for original,new in [(bh/'build/bh_gsq_device.o',peer/'device.o'),(src/'global_peer.o',peer/'global_peer.o'),(tier,prior/tier)]:link[link.index(str(original))]=str(new)
    for ar in (lib,core,platform):
        shutil.copyfile((prior if ar==lib else build)/ar,wd/ar);link[link.index(ar)]=str(wd/ar)
    def emit(dest):
        link[link.index('-o')+1]=str(dest);sp.run(link,cwd=build,check=True);return sha(dest)
    need(emit(wd/'control')==control,'T434 control mismatch')
    def unit(ar,rel,patch,pin):
        origin=src/'src/src'/rel;path=prior/'src'/rel if ar==lib else origin;need(sha(path)==pin,'source '+rel)
        dest=wd/path.name;dest.write_text(patch(path.read_text()));obj=wd/(path.name+'.o')
        line,=[v for v in lines if v.endswith(' -c '+str(origin))];cmd=shlex.split(line);cmd=cmd[:cmd.index('-MD')]
        need(cmd[0]=='/usr/bin/c++','CPU only');cmd[1:1]=['-I'+str(wd),'-I'+str(prior/'src'),'-I'+str(path.parent),'-include',str(here/'stripe22.hpp')]
        sp.run([*cmd,'-c',dest,'-o',obj],cwd=build,check=True)
        need(sp.check_output(['ar','t',wd/ar],text=True).splitlines().count(obj.name)==1,'archive member')
        sp.run(['ar','rcs',wd/ar,obj],check=True);need(sp.check_output(['ar','p',wd/ar,obj.name])==obj.read_bytes(),'object drift')
    unit(platform,'platform/direct_file_posix.cpp',lambda s:build16.patch_direct(s).replace('stripe16::','stripe22::'),'00a6e54546c887881cb642a65275bbefc8d28630bda8a2f004eb9d5410911180')
    unit(core,'core/file_reads.cpp',patch_core,'780e7f6f13a1ba368a1874b7d3f6f8079196406d6cc9f85bf388e37ac27eae2b')
    unit(lib,'models/deepseek41/prefill_ffn_stq.cpp',lambda s:change(s,'platform::pread_all(m_.experts_fd(),','stripe22::prompt(m_.experts_fd(),'),'a7ed4dc033d35f787adbbd56c7f9914764e2d7e4e9e01985a66650c93277db07')
    shutil.copytree(template,runtime,symlinks=True,ignore=lambda root,names:['basalt'] if Path(root)==template/'bin' else [])
    pin=emit(exe);need(tree(runtime)=={**tree(template),'bin/basalt':pin} and pin!=control,'runtime')
    guard();disk.write(dict(control=control,elf=pin,receipt=sha(disk.receipt),inputs={str(p):sha(p) for p in [here/'build22.py',here/'stripe22.hpp',here/'stripe22.py',wd/'layout22.inc',wd/lib,wd/core,wd/platform,prior/tier]}),disk.T/'build.json')
    print('PASS STQ22',pin,sha(disk.T/'build.json'))
if __name__=='__main__':make()
