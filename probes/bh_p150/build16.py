"""T426: private T416 derivative. Only cold reads change; placement and initial seeding untouched."""
import os,sys,shutil,shlex,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from build13 import base,bh,need,tree,sha,change,DEST,mx,model
stage=base/'T426';prior=base/'T416/cpu-mxfp4-dual';repo=base/'T394';src=repo/'src/src';build=repo/'build';wd=stage/'cpu'
control='7ae5ed96bbd42597e40d0334911ece92b03ad60a2506cf1621aac61518f665bc'

def patch_core(s):
    s=change(s,'    fd_ = fd;', '''    if(path!=stripe16::source || !stripe16::files().same(fd)) {err="invalid MX16 files";return false;}
    fd_ = fd;''')
    s=change(s,'    if (direct_.open(path, why, kReaders, mapped_elsewhere)) {','    if (direct_.open(path, why, kReaders, mapped_elsewhere) && direct_.bypasses_cache()) {')
    s=change(s,'        basalt::log::warn("basalt", "file experts read through the file cache: %s", why.c_str());','        err="MX16 direct open: "+why;return false;')
    s=change(s,'        thread_.join();','        thread_.join();\n        stripe16::files().report();')
    s=change(s,'        const uint64_t end = b.off + b.bytes;', '''        if(!stripe16::valid(b.off,b.bytes))return false;
        const uint64_t end = b.off + b.bytes;''')
    s=change(s,'at < end; at += kPiece','at < end; at = std::min(at+kPiece,stripe16::boundary(at))')
    s=change(s,'hi = std::min(at + kPiece, end);','hi = std::min({at + kPiece, end, stripe16::boundary(at)});')
    s=change(s,'    const auto by_cache = [&](const Piece& p) { landed(p, platform::pread_all(fd_, p.dst, p.copy, p.at + p.skip)); };','    const auto by_cache = [&](const Piece& p) { landed(p, false); }; // no silent fallback')
    s=change(s,'direct_.submit(pc.at, into','direct_.submit(stripe16::account(pc.at,pc.length,0), into')
    s=change(s,'direct_.is_open() ? read_direct(batch_) : read_buffered(batch_)','direct_.is_open() && read_direct(batch_)')
    return s

def patch_direct(s):
    s=change(s,'            sqe.fd = fd;\n            sqe.off = r.offset + r.done;', '''            sqe.fd = stripe16::fd_for(fd,r.offset);
            sqe.off = (r.offset & ~stripe16::odd_bit) + r.done;''')
    return change(s,'pread(fd, dst + total, p.length - total, (off_t) (p.offset + total))','pread(stripe16::fd_for(fd,p.offset), dst + total, p.length - total, (off_t) ((p.offset & ~stripe16::odd_bit) + total))')

def make():
    wd.mkdir(parents=True,exist_ok=True);lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    link=shlex.split(lines[-1])[2:-2];link.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    for old,new in [(bh/'build/bh_gsq_device.o',base/'T407/dual/device.o'),(repo/'global_peer.o',prior/'global_peer.o'),('libexpert_tier.a',prior/'libexpert_tier.a')]:link[link.index(str(old))]=str(new)
    lib='libmodel_deepseek41.a';core='libcore.a';platform='libplatform.a'
    for ar,pin in [(core,'c7c43fe3a38c0a062a48a30cd1723a4f9bd7bcf1bca7b49e51ab13f1ed0f7540'),(platform,'2e05f5c4b082869957dcead765be4fcc74570dc955ee57ad88073c7261902d44'),(lib,'63f409339465a095529476928a2679e20ea76b41b8b0acf53685ea4cbd3ef2cd')]:
        source=(prior if ar==lib else build)/ar;need(sha(source)==pin,'template '+ar);shutil.copyfile(source,wd/ar);link[link.index(ar)]=str(wd/ar)
    def emit(dest):
        link[link.index('-o')+1]=str(dest);sp.run(link,cwd=build,check=True);return sha(dest)
    need(emit(wd/'control')==control,'T416 control mismatch')
    def unit(ar,rel,patch,pin):
        file=src/rel;source=(prior/'src'/rel if ar==lib else file);need(sha(source)==pin,'pin '+str(file))
        dest=wd/file.name;dest.write_text(patch(source.read_text()));out=wd/(file.name+'.o')
        cmd,=[shlex.split(line) for line in lines if line.endswith(' -c '+str(file))];cmd=cmd[:cmd.index('-MD')]
        need(cmd[0]=='/usr/bin/c++','CPU compile');cmd[1:1]=['-I'+str(prior/'src'),'-I'+str(source.parent),'-include',str(here/'stripe16.hpp')]
        sp.run([*cmd,'-c',dest,'-o',out],cwd=build,check=True);sp.run(['ar','rcs',wd/ar,out],check=True)
    unit(platform,Path('platform/direct_file_posix.cpp'),patch_direct,'00a6e54546c887881cb642a65275bbefc8d28630bda8a2f004eb9d5410911180')
    unit(core,Path('core/file_reads.cpp'),patch_core,'780e7f6f13a1ba368a1874b7d3f6f8079196406d6cc9f85bf388e37ac27eae2b')
    for n,pin in zip(['','_ahead','_stq'],['47694943d9beae5e45ed82a8a3138865c927083bd1bc412d48bec7e5e17055ae','ad2eb8cca29c620f27c7833187d2ee0f2d651483e4135475bc967ea3cbe90e83','cc8ada97f94b5b5eb98a340958b82991fe4741a64322c2ff90cdd9eec20e7683']):
        unit(lib,model/('prefill_ffn'+n+'.cpp'),lambda s:change(s,'platform::pread_all(m_.experts_fd(),','stripe16::prompt(m_.experts_fd(),'),pin)
    runtime=stage/mx.DUAL;template=DEST/'speed';shutil.copytree(template,runtime,symlinks=True);exe=runtime/'bin/basalt';exe.unlink();pin=emit(exe)
    need(tree(runtime)=={**tree(template),'bin/basalt':pin} and pin!=control,'candidate tree');print('PASS T416 control and T426',pin)
if __name__=='__main__':os.umask(0o077);make()
