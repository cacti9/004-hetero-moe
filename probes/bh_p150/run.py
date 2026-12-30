"""Short exclusive P150a silicon run; no driver or persistent power changes."""
from pathlib import Path
import fcntl, hashlib, os, re, subprocess as sp, sys, time

ROOT=Path(__file__).resolve().parents[2]
W=ROOT/'.scratch/T368'
D=[Path('/sys/class/tenstorrent/tenstorrent!'+str(i)) for i in range(2)]
UNIT='p150-phase1.service'
# T374: the current DMA backend has an unresolved IO_PAGE_FAULT. This
# interlock is deliberately not reset by a new boot, timestamp or CLI flag.
DMA_BLOCKER='T374: 0000:19:00.0 IOMMU read fault; see reports/p150-phase3.md'

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def rd(f): return f.read_text().strip()
def snapshot():
    rows=[]
    for d in D:
        hw,=(d/'device/hwmon').glob('hwmon*')
        rows.append(tuple(int(rd(f)) for f in [d/'tt_aiclk',hw/'temp1_input',hw/'power1_input',d/'tt_heartbeat',d/'tt_therm_trip_count']))
    return rows

def safe(rows):
    return all(0<t<80000 and trip==0 for clk,t,p,h,trip in rows) and int(re.search(r'MemAvailable:\s+(\d+)',rd(Path('/proc/meminfo')))[1])>12*1024*1024

def check():
    sp.run(['systemctl','--user','is-active','--quiet','qwen-asr.service'],check=True)
    r=sp.run(['fuser','-v','/dev/tenstorrent/0','/dev/tenstorrent/1'],capture_output=True)
    require(r.returncode==1 and not r.stdout and not r.stderr,'busy device or fuser failure')
    for i,d in enumerate(D):
        require(rd(d/'tt_card_type')=='p150a' and rd(d/'tt_fw_bundle_ver')=='19.17.1.0' and (d/'device').resolve().name==['0000:49:00.0','0000:19:00.0'][i],'unexpected hardware')
        require(rd(d/'device/current_link_width')=='4' and rd(d/'device/current_link_speed').startswith('16.0 '),'link changed')
        for k in ['correctable','nonfatal','fatal']:
            require(re.search(r'TOTAL_\w+ 0$',rd(d/('device/aer_dev_'+k))),'endpoint AER')
    rows=snapshot(); require(safe(rows) and all(row[0]==800 for row in rows),f'not idle {rows}')
    return rows

def main(args):
    # Card 1 failed even without DMA. Never retry it via this launcher.
    steps=('dma0','fulldma0')
    require(len(args)==1 and args[0] in steps,DMA_BLOCKER)
    step=args[0]; args=['peer']; build='b4d656308672cdd4f9ee1d71774bf7118c1f81def5d694207b1434e82c560819'
    os.umask(0o077)
    lock=(W/'device.lock').open('a'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    require(args in [['solo'],['dual'],['peer'],['quarter','7'],['quarter','15']]+[[m,f] for m in ['decode','prefill'] for f in ['7','15','32','33']],'invalid arguments')
    for prev in ([] if args==['solo'] else ['solo'] if args==['dual'] else ['solo','dual']):
        require(any(rd(p).endswith('PASS') for p in W.glob(prev+'-*.log')),'need '+prev)
    require(hashlib.sha256((W/'p150').read_bytes()).hexdigest()==build,'unreviewed binary')
    for prior in steps[:steps.index(step)]:
        old=rd(ROOT/f'.scratch/T374/{prior}.log')
        require(build in old and old.endswith('PASS'),'incomplete isolation '+prior)
    for g in [25,26]: require(rd(Path(f'/sys/kernel/iommu_groups/{g}/type')) in ['DMA','DMA-FQ'],'IOMMU inactive')
    historic=sp.run(['journalctl','-k','-b','--no-pager','--since','@1798249990','-g','(?i)AER:|NVRM: Xid|IOMMU.*fault|IO_PAGE_FAULT|AMD-Vi: Event|tenstorrent|pcieport|oom-kill|DMAR:.*fault'],text=True,capture_output=True)
    require(historic.returncode==0 and not historic.stderr and len(historic.stdout.splitlines())==1 and '19:00.0: AMD-Vi: Event logged [IO_PAGE_FAULT domain=0x001b address=0x3e5d2c0 flags=0x0000]' in historic.stdout,'new fault or missing history')
    start=int(time.time()); log=ROOT/f'.scratch/T374/{step}.log'
    print(log,flush=True)
    with log.open('x',buffering=1) as out:
        def emit(*a): print(*a,file=out); print(*a,flush=True)
        cmd=['systemd-run','--user','--unit='+UNIT,'--pipe','--wait','--collect','-p','MemoryMax=4G','-p','MemorySwapMax=0','-p','LimitCORE=0','-p','RuntimeMaxSec=120','-p','TimeoutStopSec=5','-p','NoNewPrivileges=true','-p','TasksMax=24','/usr/bin/env','-i','PATH=/usr/bin','LC_ALL=C',str(W/'p150'),*args]
        if args==['peer']:
            full=step.startswith('full'); bank=ROOT/'.scratch/T373'/('full' if full else 'mini')
            hashes=('ba4f7354b8d8a636b77da2f0532b63f5d12b4dcc1d202ca58235c3d5e00cf1a2','08789c67f0febc66a0a592141e47b65575b66957e6572fe40ccc0fb92b279ee2') if full else ('b8c8e6f798bb2914c7b284eff1de893684da2a51277eb83ac060d7dea4c969a6','231bcce28960347ff2c3383e4a3118b05c55c8192a4fe4fa14d7b1250de49e11')
            for name,sha in zip(['ids.bin','bank.bin'],hashes):
                with (bank/name).open('rb') as f: require(hashlib.file_digest(f,'sha256').hexdigest()==sha,'bank identity')
            cmd[-2:-2]=['BH_DIAG='+step,'BH_BANK='+str(bank)]
        emit(' '.join(cmd),hashlib.sha256((W/'p150').read_bytes()).hexdigest())
        pre=check(); emit('pre',pre)
        samples=[]; p=sp.Popen(cmd,stderr=sp.STDOUT,stdout=out)
        try:
            while p.poll() is None:
                s=snapshot(); samples.append(s)
                require(safe(s),'temperature/trip/memory limit')
                time.sleep(.05)
        finally:
            if p.poll() is None:
                sp.run(['systemctl','--user','stop',UNIT],timeout=10); p.wait(timeout=10)
            time.sleep(.7)
            emit('rc',p.returncode,'samples',len(samples),'maxima',[tuple(map(max,zip(*col))) for col in zip(*samples)])
            jr=sp.run(['journalctl','-k','-b','--no-pager','--since','@'+str(start),'-g','(?i)AER:|NVRM: Xid|IOMMU.*fault|IO_PAGE_FAULT|AMD-Vi: Event|tenstorrent|pcieport|oom-kill|DMAR:.*fault'],text=True,capture_output=True)
            j=jr.stdout.strip(); require(jr.returncode in (0,1) and not jr.stderr,'journal failure')
            emit('kernel',j); post=check(); emit('post',post)
            require(j=='-- No entries --' and all(a[3]<b[3] for a,b in zip(pre,post)),'kernel or heartbeat')
        text=rd(log); print(text.split('pre ',1)[-1].split('\nrc ',1)[0],flush=True)
        require(not p.returncode and 'CLOSED mode=peer' in text and 'BH parked all opened cards' in text and 'SKIP' not in text,'incomplete silicon run')
        require(text.count('GRID id=')==1 and 'GRID id=0' in text and 'layer=19 ref=cpu' in text and 'layer=20' not in text,'wrong device path')
        require(text.count('input_matched_prefix=61440/61440')==1,'first DMA input unverified')
        emit('PASS')

if __name__=='__main__': main(sys.argv[1:])
