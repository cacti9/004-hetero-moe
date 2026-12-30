"""T404. Guarded MMIO-only load breakdown on card A with existing deployed bank."""
from pathlib import Path
import fcntl,os,subprocess as sp,sys,time,selectors
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from serial9 import flags,bh,lab
from qualify9 import idle,recent,monitor,svc,b,DEST,sha,need
out=lab/'.scratch/T404';prev=lab/'.scratch/T401'
pin='4f133aae6e8291cebdd8c0efb851a8bd6dbdd2375aa3a69ffe955bbc59365641'

def build():
    out.mkdir(exist_ok=True)
    need(sha(prev/'bh_gsq_device.cpp')=='346aa40e2a2cedf241062f3a7b3bfc9e7501cf71c759d9d04e59564f9016135c','device drift')
    need(sha(prev/'quarter.hpp')=='8481ff5b5c9d87880f03b9fdede4e8ef953a6109f87829e9325999b3011bc499','quarter')
    need(sha(bh/'build/brisc_bh_gsq.inc')=='0ba7a58aa1466a70da2ae20500d154fffab20034bbd126edaaa89c653566772e','fw')
    need(sha(bh/'build/bh_gsq_quant.o')=='48cc390c6f484e0c6576abd6c0e121afbdd752a063ca167ec29b86aaa72b2860','quant')
    s=(prev/'bh_gsq_device.cpp').read_text();a=s.index('    std::memcpy(impl_->map4');z=s.index('\n}',a)
    s='#include <cstdint>\nint profile_kind=0; thread_local uint8_t* capture10=nullptr;\n'+s[:a]+(here/'profile10.inc').read_text()+s[z:]
    s=s.replace('uint8_t *ch_base = impl_->map4 + uint64_t(ch) * kBar4WindowBytes + slot_base;', 'uint8_t *ch_base = capture10 ? capture10+(ch*128ull+slot)*pool.slot_stride : impl_->map4 + uint64_t(ch) * kBar4WindowBytes + slot_base;')
    need('capture10 ?' in s,'cpu slot capture');(out/'device.cpp').write_text(s)
    sp.run([flags[0],'-I'+str(prev),*flags[1:],'-pthread',out/'device.cpp',here/'profile10.cpp',bh/'build/bh_gsq_quant.o','-o',out/'profile'],cwd=out,check=True)
    print(sha(out/'profile'))

def run():
    cg=Path('/sys/fs/cgroup')/svc.read(Path('/proc/self/cgroup')).split('::/')[1]
    need(cg.name=='p150-profile404.service' and int(svc.read(cg/'memory.max'))==4*svc.GIB and int(svc.read(cg/'memory.swap.max'))==0,'unit')
    with (DEST.parent/'device.lock').open('a') as lock,(lab/'.scratch/T368/device.lock').open('rb') as old:
        for f in [lock,old]:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(sha(out/'profile')==pin,'profile ELF');_,_,verify=svc.artifacts('speed');verify()
        cards=b.resolve((b.A,b.B));pre=idle(cards);last=pre;tick=time.monotonic();start=int(time.time());recent(start)
        def guard():
            nonlocal last,tick
            now=time.monotonic();need(time.time()-start<40,'deadline');recent(start);b.verify(cards)
            for c in cards:svc.card_health(c)
            if now-tick>2:
                h=[c.heartbeat() for c in cards];need(all(x>y for x,y in zip(h,last)),'heartbeat');last=h;tick=now
        path=out/'profile.log'
        with path.open('x') as log:
            watch=monitor(cards)
            proc=sp.Popen([out/'profile',svc.bank_path('speed')/'bank.bin'],cwd=out,env={'PATH':'/usr/bin','BASALT_BH_SERIALS':b.A},stdin=sp.PIPE,stdout=sp.PIPE,stderr=log,bufsize=0)
            try:
                with selectors.DefaultSelector() as sel:
                    sel.register(proc.stdout,selectors.EVENT_READ)
                    for i in range(10):
                        while not sel.select(.15):guard()
                        need(proc.stdout.readline()==f'CREDIT {i}\n'.encode(),'stage '+str(i));guard()
                        if i:b.check_fds(proc.pid,cards[:1])
                        need(proc.stdin.write(b'+')==1,'credit')
                    proc.wait(timeout=5)
            finally:
                proc.stdin.close();proc.wait(timeout=6);opens=watch();time.sleep(1);recent(start);post=idle(cards);verify()
        print(path.read_text());need(proc.returncode==0 and opens==[b.A] and 'PROFILE parked' in path.read_text() and all(x>y for x,y in zip(post,pre)),'close')
        print('PASS',sha(path),opens)
if __name__=='__main__':
    os.umask(0o077);{'build':build,'run':run}[sys.argv[1]]()
