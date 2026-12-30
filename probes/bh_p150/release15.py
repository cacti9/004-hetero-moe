"""Guarded, additive hybrid2 release. No change to the T416 native bank."""
import os,fcntl,shutil,json,types,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched15 as h, smoke13
from matched15 import need,stage,sha,DEST,svc,change,mx,dual
import p150_hybrid as hy
from install_p150 import tree,sync_dir
from release13 import atomic
service=Path(svc.__file__);private=stage/'p150_service.py'

def source():
    need(sha(service)==h.SERVICE,'launcher drift')
    s=change(service.read_text(),"DUAL.update({LITE: 'ram', native.DUAL: 'speed'})", "import p150_hybrid as hybrid\nDUAL.update({LITE: 'ram', native.DUAL: 'speed', hybrid.MODE: 'speed'})")
    s=change(s,'def bank_path(mode):','def bank_path(mode):\n    if mode == hybrid.MODE:\n        return hybrid.BANK')
    s=change(s,'    if mode == native.DUAL:\n        return (80, 82)', '    if mode in (native.DUAL, hybrid.MODE):\n        return (80, 82)')
    s=change(s,"    need(mode in IQ1_MODES or mx,", "    need(mode in IQ1_MODES or mx or mode == hybrid.MODE,")
    s=change(s,'        pin = native.PINS[mode]\n    else:', '''        pin = native.PINS[mode]
    elif mode == hybrid.MODE:
        hybrid.watch(watched, data['files'], HOME_FS)
        pin = hybrid.PIN
    else:''')
    s=change(s,'def model_alias(mode):','def model_alias(mode):\n    if mode == hybrid.MODE:\n        return hybrid.ALIAS')
    s=change(s,'    if capped(mode, max_context):\n        need(f\'context', '''    if mode == hybrid.MODE:
        need(str(native.PARTS[0]) in paths and f'context {max_context} tokens ' in text, 'hybrid source/context')
        hybrid.geometry(text)
        need(len(cards)==text.count('BH bound slot=')==text.count('GRID id=')==2 and
             all(b.log_line(i) in text and f'GRID id={i} usable=120 selected=120' in text for i,b in enumerate(cards)), 'hybrid binding')
        return
    if capped(mode, max_context):
        need(f'context''')
    s=change(s,"        args[-4:-4] = tier_args(mode, opts.max_context)","""        args[-4:-4] = tier_args(mode, opts.max_context)
    elif mode == hybrid.MODE:
        args[args.index('--vram-reserve-mib')+1] = '1792'
        args[-4:-4] = ['--diag-tier-ram','210','--diag-tier-vram','32']""")
    s=change(s,'    if peer:\n        env.update(','''    if mode == hybrid.MODE:
        env['BASALT_HYBRID_MX'] = str(native.PARTS[0])
    if peer:
        env.update(''')
    s=change(s,"                if mode in native.PINS:\n                    need(","""                if mode == hybrid.MODE:
                    need({str(pack),str(native.PARTS[0])} <= paths, 'hybrid descriptor drift')
                if mode in native.PINS:
                    need(""")
    s=change(s,'    modes = IQ1_MODES + ', '    modes = IQ1_MODES + ((hybrid.MODE,) if hybrid.ACTIVE.is_file() else ()) + ')
    return change(s,'speed2/ram2/ram2-lite or native dual','speed2/ram2/ram2-lite/hybrid2 or native dual')

def check():
    h.candidate(dual)[2]();private.write_text(source());m=types.ModuleType('staged15');m.__file__=str(service);exec(compile(private.read_text(),str(private),'exec'),vars(m))
    for mode in (*svc.IQ1_MODES,*mx.PINS):
        need(svc.bank_path(mode)==m.bank_path(mode) and svc.model_alias(mode)==m.model_alias(mode) and svc.memory_limits(mode)==m.memory_limits(mode),'legacy profile')
    need(m.bank_path(hy.MODE)==h.BANK and m.model_alias(hy.MODE)==hy.ALIAS and m.memory_limits(hy.MODE)==(80,82),'profile')
    for arm in ['audit8','audit']:
        t=svc.engine_log(stage/arm/'0');hy.geometry(t)
        try:hy.geometry(t.replace('92:296','92:297',1))
        except RuntimeError:pass
        else:raise RuntimeError('accepted invalid rank bounds')
    print('PASS offline launcher',sha(private))

def publish():
    h.inactive();need(private.read_text()==source() and hy.PIN==h.CANDIDATE,'launcher drift');hy.commit()
    from table15 import verify
    for lab,d in zip(h.LABELS,hy.AUDITS+hy.SPEED,strict=True):
        need(sha(stage/lab/'complete.json')==d,'receipt '+lab)
        verify(lab)
    with (DEST.parent/'device.lock').open('a') as lock,(h.base/'T368/device.lock').open('rb') as legacy:
        for f in [lock,legacy]:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        h.inactive();svc.health(dual,pre=True);h.candidate(dual)[2]()
        for m in (*svc.IQ1_MODES,*mx.PINS):svc.artifacts(m)[2]()
        names=[hy.MODE,'hybrid-bank.json',hy.ACTIVE.name];need(not any(os.path.lexists(DEST/n) for n in names),'fresh hybrid release required')
        shutil.copy2(service,stage/'prior-service.py');need(sha(stage/'prior-service.py')==h.SERVICE,'backup')
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.hybrid-') as tmp:
            p=Path(tmp);shutil.copytree(h.runtime,p/hy.MODE,symlinks=True);shutil.copyfile(h.SEAL,p/names[1]);(p/names[2]).write_bytes(hy.commit())
            need(tree(p/hy.MODE)==tree(h.runtime) and sha(p/names[1])==hy.SEAL,'staging')
            for f in p.rglob('*'):
                if f.is_file() and not f.is_symlink():
                    with f.open('rb') as x:os.fsync(x.fileno())
            for n in names:(p/n).rename(DEST/n)
            sync_dir(DEST)
        m=types.ModuleType('hybrid_release');m.__file__=str(service);exec(compile(source(),str(private),'exec'),vars(m));m.artifacts(hy.MODE)[2]()
        h.inactive();atomic(private,h.SERVICE);print('PASS publish',sha(service),sha(hy.ACTIVE))

def rollback():
    # Disable discovery first. Leave the sealed runtime and all weights intact.
    prior=stage/'prior-service.py'
    with (DEST.parent/'device.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        h.inactive();svc.health(dual,pre=True)
        need(sha(service)==sha(private) and sha(prior)==h.SERVICE,'refuse to replace changed launcher')
        need(hy.ACTIVE.read_bytes()==hy.commit(),'unknown hybrid commit')
        atomic(prior,sha(private));print('restored',sha(service))

def smoke():
    h.inactive();need(sha(service)==sha(private),'launcher');fn=smoke13.prepare();out=stage/'smoke';out.mkdir(mode=0o700)
    for ctx in [8192,262144]:
        h.inactive();svc.health(hy.MODE,pre=True);exe,_,verify=svc.artifacts(hy.MODE,ctx);need(sha(exe)==hy.PIN,'image')
        fn(hy.MODE,(svc.binding.A,svc.binding.B),out,ctx);verify();h.inactive();svc.health(hy.MODE,pre=True)
        r=json.loads((out/f'{hy.MODE}-{ctx}.json').read_bytes());text=svc.engine_log(Path(r['session']));hy.geometry(text)
        need('HY15 DECODE' in text and 'HY15 EXACT' not in text and 'BH EXACT' not in text,'diagnostics')
    print('PASS hybrid smoke')
if __name__=='__main__':
    os.umask(0o077);{'check':check,'publish':publish,'smoke':smoke,'rollback':rollback}[sys.argv[1]]()
