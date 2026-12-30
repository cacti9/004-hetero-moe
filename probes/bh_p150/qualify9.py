"""Phase 9B fail-closed interlock. One physical solo B attempt; conditional parity A+B only."""
import fcntl,json,os,re,selectors,subprocess as sp,sys,time
from pathlib import Path
lab=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(lab/'scripts'),str(Path(__file__).resolve().parent)]
import p150_binding as b
import p150_service as svc
from install_p150 import DEST,sha,stamp,need
from smoke9 import monitor
out=lab/'.scratch/T399'
unit='p150-qualify399.service'
pins={'peer':'73ce52dbb6bc834747ba729c3bf7f0e8cc893c8f1bbb61554379fb30c7d0f3a9',
      'ids.bin':'b78a8213209ac6ea1586b2fc68da9d1c62eee64bb7e70f9dd80b2d04d9d09f42',
      'bank.bin':'e294afbb73611cbaa753fe43b1734bdbba17623dc6d024ee24d4c4445787b174'}

def idle(cards):
    b.verify(cards)
    svc.journal()
    for card in cards:svc.card_health(card,idle=True)
    need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR not active')
    need(svc.psutil.virtual_memory().available>12*svc.GIB,'memory')
    return [c.heartbeat() for c in cards]

def inputs():
    need(sha(lab/'.scratch/T398/speed.json')=='5978f6a7e7a830ea0343fe44a40c4f8f613fc92339adca7b77c1e3de528ce4c7','phase 9A required')
    before={k:stamp(out/k) for k in pins}
    for k,h in pins.items():need(sha(out/k)==h and stamp(out/k)==before[k],'input drift '+k)
    return before

def check_inputs(before):
    need(all(stamp(out/k)==v for k,v in before.items()),'input changed')

def recent(since):
    r=sp.run(['journalctl','-k','-b','--since','@'+str(since),'--no-pager','--all','-o','cat'],text=True,capture_output=True,timeout=3,check=True)
    need(not r.stderr,'journal unavailable')
    for line in r.stdout.splitlines():
        need(not svc.FAULT.search(line) and not re.search('tenstorrent|pcieport',line,re.I),'new kernel event: '+line[:240])

def stage(name,devices,cards,before,cg):
    pre=idle(cards)
    for c,h in zip(cards,pre):need(0<h<180000,'not the recent rescan')
    check_inputs(before)
    start=int(time.time());begin=time.monotonic()
    path=out/(name+'.log')
    serials=[c.serial for c in devices]
    env={'BASALT_BH_SERIALS':','.join(serials),'BH_BANK':str(out),'BH_DIAG':name,'PATH':'/usr/bin','LC_ALL':'C'}
    total=148*len(devices)
    samples=[];last=pre[:];tick=[begin]*len(cards)
    sensors=[next((c.pci/'hwmon').glob('hwmon*'))/'temp1_input' for c in cards]
    def guard():
        b.verify(cards)
        now=time.monotonic()
        need(now-begin<65,'run timeout')
        need(svc.psutil.virtual_memory().available>12*svc.GIB,'memory headroom')
        for i,c in enumerate(cards):
            svc.card_health(c)
            value=c.heartbeat()
            if value>last[i]:tick[i]=now
            need(value>=last[i] and now-tick[i]<2,'stalled heartbeat')
            last[i]=value
        recent(start)
        samples.append([int(svc.read(s)) for s in sensors])
    guard()
    with path.open('x') as log:
        watcher=monitor(cards)
        p=sp.Popen([out/'peer'],cwd=out,env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=log,bufsize=0)
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout,selectors.EVENT_READ)
                for step in range(-1,total):
                    while not sel.select(.05):guard()
                    line=p.stdout.readline()
                    need(line==f'CREDIT {step}\n'.encode(),f'{name}: missing credit {step}; inspect {path}')
                    if step==0:b.check_fds(p.pid,devices)
                    guard()
                    need(p.stdin.write(b'+')==1,'credit error')
                while p.poll() is None:
                    guard()
                    try:p.wait(timeout=.05)
                    except sp.TimeoutExpired:pass
        finally:
            p.stdin.close() # no further launch credits, including on a guard veto
            try:p.wait(timeout=7)
            except sp.TimeoutExpired:
                p.terminate();p.wait(timeout=3)
            opened=watcher()
            time.sleep(1) # allow delayed faults and idle clock transition before the gate
            print(name,'exit',p.returncode,'samples',len(samples),'max_mC',list(map(max,zip(*samples))),flush=True)
            recent(start)
            post=idle(cards)
    text=path.read_text()
    check_inputs(before)
    need(p.returncode==0 and set(opened)==set(serials) and all(x<y for x,y in zip(pre,post)),'device lifecycle')
    need(text.count('BH bound slot=')==len(devices) and text.count('GRID id=')==len(devices),'device set')
    for i,c in enumerate(devices):
        need(c.log_line(i) in text and f'GRID id={i} usable=120 selected=120' in text and
             f'DMA id={i} mapped_kib=1024 mode=KMD_NOC_DMA' in text and f'MOE id={i} dma=1 seq=1' in text and
             f'MOE id={i} input_matched_prefix=61440/61440' in text,'transport evidence')
        role=int(c.serial==b.B)
        need(f'BH card={role} prefill=0 calls=128 pairs=768 ' in text and
             f'BH card={role} prefill=1 calls=20 pairs=10240 ' in text,'call count')
    need(text.count('BH parked all opened cards')==1 and not re.search('STOP|mismatch|failure|timeout',text,re.I),'park or error')
    entries=re.findall(r'^OK layer=(\d+) rows=(\d+) rel_L2=(\S+)$',text,re.M)
    want=[(2*(it%20)+int(c.serial==b.B),rows) for n,rows in [(128,6),(20,512)] for it in range(n) for c in devices]
    need([(int(l),int(t)) for l,t,_ in entries]==want and all(0<=float(r)<.02 for _,_,r in entries),'coverage or rel_L2')
    worst={str(t):max(float(r) for _,n,r in entries if int(n)==t) for t in [6,512]}
    need(int(svc.read(cg/'memory.swap.current'))==0 and not any(int(line.split()[1]) for line in svc.read(cg/'memory.events').splitlines() if line.split()[0] in ('max','oom','oom_kill')),'resource events')
    result=dict(stage=name,pre=pre,post=post,opens=opened,max_rel_l2=worst,checks=len(entries),samples=len(samples),max_mC=list(map(max,zip(*samples))),log=sha(path),park=True)
    with (out/(name+'.json')).open('x') as f:json.dump(result,f)
    print('PASS',result,flush=True)

def main():
    os.umask(0o077)
    need(sys.argv[1:] in (['check'],['once']),'check | once')
    with (DEST.parent/'device.lock').open('a') as lock,(lab/'.scratch/T368/device.lock').open('rb') as legacy:
        for h in [lock,legacy]:fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(not (out/'attempt').exists(),'qualification already consumed; do not retry')
        cards=b.resolve((b.A,b.B))
        before=inputs()
        need([c.pci.name for c in cards]==['0000:49:00.0','0000:19:00.0'],'not the operator rescan')
        h=idle(cards);time.sleep(.4)
        need(all(x<y for x,y in zip(h,idle(cards))),'heartbeat')
        recent(int(time.time()))
        print('verified',cards,h,flush=True)
        if sys.argv[1]=='check':return
        cg=Path('/sys/fs/cgroup')/svc.read(Path('/proc/self/cgroup')).split('::/')[1]
        need(cg.name==unit and int(svc.read(cg/'memory.max'))==4*svc.GIB and int(svc.read(cg/'memory.swap.max'))==0,'unit')
        with (out/'attempt').open('x') as f:
            f.write(str(time.time_ns()));f.flush();os.fsync(f.fileno())
        try:
            stage('solo',cards[1:],cards,before,cg)
            stage('dual',cards,cards,before,cg)
        except BaseException:
            (out/'QUARANTINE').touch(exist_ok=False)
            print('STOP: 413D re-quarantined. Do not retry.',flush=True)
            raise
        (out/'passed').touch(exist_ok=False)
if __name__=='__main__':main()
