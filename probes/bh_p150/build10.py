"""T404: out-of-tree Phase 9 reproducing link, async wait at ExpertTier::attach."""
import json,os,shlex,shutil,subprocess as sp,sys,concurrent.futures as pool
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from dual9 import change,here,lab,flags,bh
from install_p150 import DUAL,DUAL_PINS,SERIAL_PINS,MODES,need,sha,tree,DEST
base=lab/'.scratch';stage=base/'T404';old=base/'T401';modes=('speed2','ram2','iq2-dual','speed')

def peer(out,dual):
    out.mkdir(exist_ok=True)
    src=old if dual else base/'T388';defs=['-DP150_DUAL'] if dual else []
    for name,h in [('bh_peer.hpp','57a8bd68ca74cb897660943c682ccc8ad8f6cbde9e82974cc13905ed6bac23be'),('quarter.hpp','8481ff5b5c9d87880f03b9fdede4e8ef953a6109f87829e9325999b3011bc499'),('global_peer.cpp','32df2c66a911597828af45acd1c81d39db03bbb42bfacfbee62a9c1575673c2d' if dual else '1cf37e90e8f778cd94c12302678cc0a5cb8f6ec921abd962609877f663026ade')]:
        need(sha(src/name)==h,'peer template');shutil.copyfile(src/name,out/name)
    need(sha(old/'bh_gsq_device.cpp')=='346aa40e2a2cedf241062f3a7b3bfc9e7501cf71c759d9d04e59564f9016135c','device')
    s=(old/'bh_gsq_device.cpp').read_text()
    s=change(s,'void BlackholeDevice::write_expert_slot(', '#include "fill10.inc"\nvoid BlackholeDevice::write_expert_slot(')
    s=change(s,'uint8_t *ch_base = impl_->map4 + uint64_t(ch) * kBar4WindowBytes + slot_base;', '''uint8_t *ch_base = sink10 ? sink10+uint64_t(ch*4+slot)*pool.slot_stride : impl_->map4 + uint64_t(ch) * kBar4WindowBytes + slot_base;''')
    s=change(s,'    fence_after_mmio_write();\n}\n\nvoid BlackholeDevice::write_tile_l1', '''    fence_after_mmio_write();
    if (std::getenv("BH_VERIFY") && offset >= (320ull<<20) && bytes>=2488320 && bytes%2488320==0) {
        for (size_t i:{size_t(0),bytes/2,bytes-4}) {
            tenstorrent_noc_read r{};
            r.argsz=sizeof(r); r.x=kDramX[channel]; r.y=kDramY[channel]; r.width=4; r.addr=offset+i;
            uint32_t word;std::memcpy(&word,static_cast<const uint8_t*>(src)+i,4);
            if(::ioctl(impl_->fd,TENSTORRENT_IOCTL_NOC_READ,&r)!=0 || r.value!=word) throw std::runtime_error("BH BAR4 readback");
        }
    }
}

void BlackholeDevice::write_tile_l1''')
    (out/'device.cpp').write_text(s)
    s=(out/'global_peer.cpp').read_text()
    s=change(s,'namespace p150 {','''#include <future>
#include <cstring>
#include <map>
namespace bh_gsq {
extern thread_local uint8_t* sink10;
void fill10(const ExpertPoolLayout&,const uint8_t*,uint8_t*,size_t);
}
namespace p150 {''')
    s=change(s,'    State(const std::string& dir', '#include "loader10.inc"\n    State(const std::string& dir')
    s=change(s,'), bank(dir+"/bank.bin",ids.size()*(GU+DN));',''');
        require(hot,"fast path needs hot bank");
        auto bank=std::make_shared<Input>(dir+"/bank.bin",ids.size()*(GU+DN));''')
    a=s.index('        std::vector<uint8_t> gu(GU)');z=s.index('    void loop()',a)
    cards='for(int c=0;c<2;c++) cards[c]=std::make_unique<Card>(c,width,true);' if dual else 'require(width==75 && mode==Mode::dma0,"single"); cards[0]=std::make_unique<Card>(0,width,true);'
    s=s[:a]+'        '+cards+'''
        loading=std::async(std::launch::async,[this,bank,t0]{load10(bank,t0);}).share();
        worker=std::thread([this]{loop();});
    }
'''+s[z:]
    s=change(s,'        if(!worker.joinable()) return;', '''        if(!worker.joinable()) return;
        loading.wait();''')
    s=change(s,'std::lock_guard lock(s->m);','s->wait10();\n    std::lock_guard lock(s->m);')
    s=change(s,'BhP150Peer::BhP150Peer(const std::string& dir,int width,Mode mode) : s(std::make_unique<State>(dir,width,mode)) {}\nBhP150Peer::~BhP150Peer()=default;', '''// Keep the class definition identical in all previously compiled translation units.
namespace {
struct Pending {std::mutex m; std::map<const BhP150Peer*,std::shared_future<void>> entries;};
Pending& pending(){static Pending p;return p;}
}
BhP150Peer::BhP150Peer(const std::string& dir,int width,Mode mode) : s(std::make_unique<State>(dir,width,mode)) {
    auto& p=pending(); std::lock_guard lock(p.m);p.entries.emplace(this,s->loading);
}
BhP150Peer::~BhP150Peer(){auto& p=pending(); std::lock_guard lock(p.m);p.entries.erase(this);}
void await_bank10(const BhP150Peer* peer){
    auto& p=pending();std::shared_future<void> ready;
    {std::lock_guard lock(p.m);ready=p.entries.at(peer);}
    ready.get();
}''')
    (out/'global_peer.cpp').write_text(s)
    for name in ['device','global_peer']:sp.run([*flags,*defs,'-c',name+'.cpp','-o',name+'.o'],cwd=out,check=True)

def compile_one(build,lines,orig,src,work):
    line,=[s for s in lines if s.endswith(' -c '+str(orig))]
    cmd=shlex.split(line);obj=build/cmd[cmd.index('-o')+1];dest=work/obj.name
    cmd=cmd[:cmd.index('-MD')]+['-iquote',orig.parent,'-c',src,'-o',dest]
    sp.run(cmd,cwd=build,check=True);return dest

def rounds(template,lines,out):
    build=template/'build';src=template/'src/src/program/serve';work=out/'src/program/serve'
    shutil.copytree(src,work)
    sp.run(['patch','--fuzz=0','-p1','-i',here/'rounds10.patch'],cwd=out,check=True)
    files=['session_'+x+'.cpp' for x in ['engine','park','pool','request','request_read','swap','write']]+['batch_round.cpp','slot_window.cpp']
    with pool.ThreadPoolExecutor(4) as ex:objs=list(ex.map(lambda n:compile_one(build,lines,src/n,work/n,out),files))
    ar=out/'libserve_shared.a';shutil.copyfile(build/ar.name,ar);sp.run(['ar','rcs',ar,*objs],check=True)
    return ar

def build(m,flavor):
    dual=m in DUAL;single=DUAL.get(m,m);template=base/MODES[single][0];build=template/'build'
    fast=flavor not in ['p9','audit9'];diag=flavor in ['audit9','audit10','auditFull']
    wd=stage/flavor/m;wd.mkdir(parents=True,exist_ok=True)
    work=old/single if dual else build
    lines=sp.check_output(['ninja','-t','commands','basalt'],cwd=build,text=True).splitlines()
    args=shlex.split(lines[-1])[2:-2];args.remove('-Wl,--dependency-file=CMakeFiles/basalt.dir/link.d')
    idx=args.index(str(bh/'build/bh_gsq_device.o'));args[idx]=str((old if dual else base/'T398')/'device.o')
    pidx=args.index(str(template/'global_peer.o'));tidx=args.index('libexpert_tier.a');dest=args.index('-o')+1
    if dual:args[pidx]=str(old/'global_peer.o');args[tidx]=str(work/'libexpert_tier.a')
    def link(path):
        args[dest]=str(path);sp.run(args,cwd=build,check=True);return sha(path)
    pin={**SERIAL_PINS,**DUAL_PINS}[m];need(link(wd/'control')==pin,'phase 9 control '+m)
    if fast:
        folder=stage/('dual' if dual else 'single');args[pidx]=str(folder/'global_peer.o');args[idx]=str(folder/'device.o')
        ar=wd/'libexpert_tier.a';shutil.copyfile(work/ar.name,ar)
        name='expert_tier_ram.cpp';orig=template/'src/src/core'/name
        s=(work/name if dual else orig).read_text()
        s=change(s,'#include "basalt/core/expert_tier.hpp"','#include "basalt/core/expert_tier.hpp"\nnamespace p150 {void await_bank10(const BhP150Peer*);}')
        s=change(s,'    if (!land_ram(err)) return false;', '''    if (bh_) {
        try { p150::await_bank10(bh_.get()); }
        catch (const std::exception& ex) {err=ex.what(); return false;}
    }
    if (!land_ram(err)) return false;''')
        (wd/name).write_text(s);obj=compile_one(build,lines,orig,wd/name,wd)
        sp.run(['ar','rcs',ar,obj],check=True);args[tidx]=str(ar)
    if diag:
        folder=stage/('rounds-'+single)
        if not (folder/'sealed').exists():
            folder.mkdir(exist_ok=True);rounds(template,lines,folder);(folder/'sealed').touch()
        serve=folder/'libserve_shared.a'
        if flavor=='auditFull':
            # Only in a private greedy, one-slot experiment. Ask DSpark for its five
            # actual drafts; keep context clamps and the existing lookup override.
            file='src/program/serve/slot_window.cpp';orig=template/'src'/file
            s=(folder/file).read_text()
            s=change(s,'    int T = w.T;', '''    if (lone_round && !w.from_sfx && !is_tree && !w.cost_planned && own<=0 && sl.n_dr>0)
        w.T=std::min(most,1+std::min(5,sl.n_dr));
    int T = w.T;''')
            s=change(s,'? drafts_ahead(T, s.max_window()) : 0;', '? (lone_round ? std::min(5,s.max_window()-1) : drafts_ahead(T, s.max_window())) : 0;')
            (wd/'slot_window.cpp').write_text(s)
            # Compile beside the patched headers; preserve all other diagnostics.
            tmp=wd/'serve';shutil.copytree((folder/file).parent,tmp);(tmp/'slot_window.cpp').write_text(s)
            obj=compile_one(build,lines,orig,tmp/'slot_window.cpp',wd)
            shutil.copyfile(serve,wd/serve.name);serve=wd/serve.name
            sp.run(['ar','rcs',serve,obj],check=True)
        args[args.index('libserve_shared.a')]=str(serve)
    run=wd/'runtime';shutil.copytree(DEST/m,run,symlinks=True)
    need(sha(run/'bin/basalt')==pin,'original runtime');(run/'bin/basalt').unlink()
    new=link(run/'bin/basalt');need(tree(run)=={**tree(DEST/m),'bin/basalt':new},'runtime tree')
    (wd/'pin').write_text(new+'\n');print(m,flavor,new,flush=True)

if __name__=='__main__':
    os.umask(0o077)
    for arg in sys.argv[1:]:
        if arg in ('dual','single'):peer(stage/arg,arg=='dual')
        else:
            m,flavor=arg.split(':');need(m in modes and flavor in ('audit9','audit10','auditFull','fast','p9'),'variant');build(m,flavor)
