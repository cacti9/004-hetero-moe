"""T380 one-shot bar0 L20 control then BAR4-only diagnostic, no DMA branch."""
import os,sys,hashlib,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent
lab=here.parents[1]; out=lab/'.scratch/T380'; bh=lab/'.scratch/T368/bh-gsq-tp4'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def pinned(p,h):
    require(sha(p)==h,'unexpected input '+str(p));return p.read_text()
def change(s,a,b):
    require(s.count(a)==1,a);return s.replace(a,b)
def build():
    require(not (out/'bar0.log').exists(),'one shot consumed');out.mkdir(exist_ok=True)
    dev=pinned(bh/'src/bh_gsq_device.cpp','5dde5aa848f6bd36e90ec96962b9bea66a8cca4963cdd41988a41bd79852e650')
    dev=dev[:dev.index('    if (!dma_enabled)')]+(here/'isolate.inc').read_text()+dev[dev.index('\n}\n\nBlackholeDevice::~'):]
    (out/'device.cpp').write_text(dev)
    peer=pinned(here/'bh_peer.cpp','f4db4a3586b4c221cf276636723932259cc10a9beaf4705b797151fa09e20ddb')
    # Preserve virtual layer/slot/card indexing and the entire L20 test including its weights.
    (out/'control.cpp').write_text(change(peer,'d(id,dma) {','d(0,false) { require(id==1 && !dma,"L20 control only");'))
    main=pinned(here/'main.cpp','0565f83b70c6bcf86297753779e75e990d472dab9c9b1d21708939a0f5016a32')
    main=main[:main.index('    if(mode=="peer")')]+'''    if(mode!="peer" || !std::getenv("BH_DIAG")) throw std::runtime_error("launcher");
    std::string step=std::getenv("BH_DIAG");
    if(step=="bar1") return peer_test(); // T374 logical mode, forced to physical 0 in control.cpp
    if(step!="read1") throw std::runtime_error("unknown diagnostic");
    Device only(1,false); // constructor only: translation + readback, no worker firmware
'''+main[main.index('}\nint main('):]
    (out/'main.cpp').write_text(main)
    require(sha(here/'peer_test.cpp')=='d8829291e08e458c9fdaab3e36f328a1a9a0b9a5d0de35386bad22ff64f9032d','T374 control')
    require(sha(bh/'build/brisc_bh_gsq.inc')=='0ba7a58aa1466a70da2ae20500d154fffab20034bbd126edaaa89c653566772e','firmware')
    sp.run(['nice','-n','19','g++','-std=gnu++20','-O3','-march=x86-64-v4','-ffp-contract=off','-pthread','-I'+str(here),'-I'+str(bh/'src'),'-I'+str(bh/'build'),'device.cpp','control.cpp','main.cpp',here/'peer_test.cpp',bh/'src/bh_gsq_quant.cpp','-o','isolate'],cwd=out,check=True)
    print(sha(out/'isolate'))

def run():
    require((lab/'.scratch/T379/live/trace.log').read_text().rstrip().endswith('PASS T379'),'incomplete Phase 4A')
    require(not (out/'bar0.log').exists() and not (out/'read1.log').exists(),'one shot consumed')
    runner=pinned(here/'run.py','bf6095bfd9a1a45d7167a9e4ca154873008629d1a0cd0221abd2bcf7f354a49f')
    for a,b in [("steps=('dma0','fulldma0')","steps=('bar0','read1')"),('b4d656308672cdd4f9ee1d71774bf7118c1f81def5d694207b1434e82c560819',EXPECTED),("'BH_DIAG='+step","'BH_DIAG='+('bar1' if step=='bar0' else 'read1')")]:runner=change(runner,a,b)
    require(runner.count("W/'p150'")==3 and runner.count('.scratch/T374/')==2,'launcher')
    runner=runner.replace("W/'p150'","ROOT/'.scratch/T380/isolate'").replace('.scratch/T374/','.scratch/T380/')
    runner=runner[:runner.index('        require(not p.returncode')]+'''        require(not p.returncode and 'CLOSED mode=peer' in text and 'STOP' not in text,'incomplete silicon run')
        i=steps.index(step)
        require(text.count('GRID id=')==1 and f'GRID id={i}' in text and f'TRANSPORT id={i}' in text and 'iova=none dma=0' in text,'device path')
        if not i:
            require('layer=20 ref=cpu' in text and 'BH parked all opened cards' in text and 'MOE id=0 dma=0' in text,'control')
        else:
            require(text.count('bytes=64 OK')==8 and 'MOE id=' not in text and 'ncrisc=' not in text,'readback')
        emit('PASS')
'''
    scope=dict(__file__=str(here/'run.py'));exec(compile(runner,'T380-guard','exec'),scope)
    for i,d in enumerate(scope['D']):
        require(scope['rd'](d/'tt_serial')==('0000040331924050','000004033192413D')[i] and (d/'device/iommu_group').resolve().name==str(26-i),'hardware identity')
    scope['main'](['bar0']);scope['main'](['read1'])
EXPECTED='c0ea0545d4cfb71f8f225f513629387acadfd770ec41e0e7db78cb7cbacd6bf1'
if __name__=='__main__':
    os.umask(0o077);os.chdir(lab)
    if sys.argv[1:]==['build']:build()
    elif sys.argv[1:]==['run']:run()
    else:raise SystemExit('build | run')
