"""Single authorized T440 cross-card replay, only on a fresh failing singleton capture."""
from pathlib import Path
import fcntl, json,os,re,subprocess as sp,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import diagnose19 as d
from diagnose19 import stage,need,svc,c,sha
from smoke9 import monitor

def ready(label):
    d.authorize(label);need(d.APPROVAL=='97a8a9df-4826-4fa5-aec1-24e0a9f55dcc' and time.time()+150<d.UNTIL,'remaining time')
    d.candidate(c.DUAL)[2]();svc.health(c.DUAL,pre=True);svc.check_port(svc.PORT)
    need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')
    for mode in ('hi','long'):
        sub=stage/mode/'0';text=svc.engine_log(sub);trace=(sub.parent/'trace.log').read_text()
        need(text.count('BH parked all opened cards')==1 and 'failure' not in text and 'BH19 observer error' not in text and not (sub/'auth').exists() and trace.count('EXIT 0 0')==1 and '"sample": "post"' in trace,'teardown '+mode)
    need('BH19 capture=1 ' in text and 'error: bad BH output' in text,'no replayable failure')
    capture,=stage.glob('bad-*.bin');need(d.h.stamp(capture)[2]==30784 and capture.stat().st_mtime_ns>(stage/'long').stat().st_ctime_ns-400*10**9,'capture')
    exe=stage/'cpu/replay';need(sha(exe)=='10450f94fa61b7f890f30f86f8560729fe73dbdabcc3cdd5e76427a15b60dd81','replay pin')
    return capture,exe

def run():
    cg=Path('/sys/fs/cgroup')/svc.read(Path('/proc/self/cgroup')).split('::/')[1]
    need(cg.name=='p150-replay440.service' and int(svc.read(cg/'memory.swap.max'))==0 and int(svc.read(cg/'memory.max'))==2*svc.GIB,'cgroup')
    with (d.DEST.parent/'device.lock').open('rb') as lock,(d.base/'T368/device.lock').open('rb') as prior:
        for f in [lock,prior]:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cap,exe=ready('long');cards=svc.select_cards(c.DUAL);hb=[x.heartbeat() for x in cards]
        serials=[x.serial for x in cards];env=dict(PATH='/usr/bin',BASALT_BH_SERIALS=','.join(serials),BH19_REPLAY=d.APPROVAL)
        print('replay',sha(cap),serials,flush=True)
        with (stage/'replay.once').open('x') as f:f.write(sha(cap))
        gate=stage/'replay.permit'
        with gate.open('x') as f:f.write(f'{d.APPROVAL} {d.UNTIL}\n')
        watch=monitor(cards)
        try:
            with (stage/'replay.log').open('x') as log:
                p=sp.Popen([exe,'--guarded',cap,c.BANK],env=env,stdout=log,stderr=sp.STDOUT)
                try:
                    start=time.monotonic()
                    while p.poll() is None:
                        need(time.monotonic()-start<60,'replay timeout')
                        for x in cards:svc.card_health(x)
                        try:p.wait(timeout=.25)
                        except sp.TimeoutExpired:pass
                finally:
                    if p.poll() is None:p.wait(timeout=15)
        finally:
            gate.unlink(missing_ok=True);opened=watch();time.sleep(1.2);svc.health(c.DUAL,cards=cards);d.h.inactive()
            need(all(x.heartbeat()>a for x,a in zip(cards,hb)),'heartbeats')
        text=(stage/'replay.log').read_text();print(text,'exit',p.returncode,flush=True)
        need(opened==serials[::-1] and all(x.log_line(i) in text for i,x in enumerate(cards)),'binding')
        need(re.findall('BH19 parked card=(.) seq=1 ',text)==['1','0'],'park')
        print('RELEASED',sha(stage/'replay.log'),flush=True)

if __name__=='__main__':
    os.umask(0o077);run()
