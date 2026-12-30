"""Build a private launcher overlay. Publish only during the approved window after parity + speed review."""
import fcntl,inspect,json,os,shutil,sys,tempfile,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched13 as h
from matched13 import stage,sha,need,change,svc,mx,DEST
from install_p150 import LAB,tree,sync_dir,stamp
service=LAB/'scripts/p150_service.py'
ORIGINAL='4c3b10d954a93db92e6a6cd4c1e6ea9f1355971ff13c1c53c2c1d6a75dda0f13'
PINS={mx.DUAL:h.CANDIDATE,'speed2':'43435c1ff2235c55f2b17f9654f74df4e7fe9a6744f0d3a37e315b767286a2f6'}
SPEED='32cb846a646c526caf978566424e00cc3e8efb76bc7af8070efbd13934bb0853'
LONG='f33bef030af7afa260209b6cb664038157660b269b6e14314e837d286c3de5df'

def source():
    need(sha(service)==ORIGINAL,'operator launcher changed; rebase before staging')
    s=service.read_text()
    s=change(s,'STOCK = native.SOLO',f'''import p150_geometry13
STOCK = native.SOLO
# T416 is additive: keep T407 at 8K on speed2 and both earlier trees for rollback.
CAP_PINS = {PINS!r}


def capped(mode, context):
    return mode == native.DUAL or (mode == 'speed2' and context > 8192)


def tier_args(mode, context):
    if mode == native.DUAL:
        return ['--diag-tier-ram', '82', '--diag-tier-vram', '16']
    if mode == STOCK:
        args = ['--diag-tier-ram', str(native.SHAPE[2])]
        if context == 8192:
            args += ['--diag-tier-vram', str(native.SHAPE[1])]
        return args
    return []
''')
    s=change(s,"    if mode == LITE:\n        # T408", "    if mode == native.DUAL:\n        return (80, 82)\n    if mode == LITE:\n        # T408")
    s=change(s,"    expected = {**data['trees'][single], 'bin/basalt': pin}","""    if capped(mode, max_context):
        bin_mode = 'phase13/' + mode
        engine = DEST / bin_mode / 'bin/basalt'
        pin = CAP_PINS[mode]
    expected = {**data['trees'][single], 'bin/basalt': pin}""")
    s=change(s,"        shape = native.geometry(text, mode)\n        if max_context == 8192:\n            need(shape == native.SHAPE, 'native benchmark placement changed')", """        shape = (p150_geometry13 if mode == native.DUAL else native).geometry(text, mode)
        if mode == STOCK and max_context == 8192:
            need(shape == native.SHAPE, 'native benchmark placement changed')""")
    s=change(s,'    text = engine_log(folder)\n    if mode in native.PINS:', '''    text = engine_log(folder)
    if capped(mode, max_context):
        need(f'context {max_context} tokens ' in text, 'context mismatch')
    if mode in native.PINS:''')
    s=change(s,"""        if opts.max_context == 8192:
            args[-4:-4] = ['--diag-tier-ram', str(native.SHAPE[2]), '--diag-tier-vram', str(native.SHAPE[1])]
        else:
            args[-4:-4] = ['--diag-tier-ram', str(native.SHAPE[2])]""","        args[-4:-4] = tier_args(mode, opts.max_context)")
    return s

def check():
    for mode,pin in PINS.items():
        exe=stage/mode/'bin/basalt';stamp(exe);need(sha(exe)==pin,'candidate')
    candidate=source();private=stage/'p150_service.py';private.write_text(candidate)
    mod=types.ModuleType('private13');mod.__file__=str(service)
    exec(compile(candidate,str(private),'exec'),vars(mod))
    for mode in (*svc.IQ1_MODES,*mx.PINS):
        for ctx in (8192,262144):
            need(mod.model_alias(mode)==svc.model_alias(mode) and mod.capped(mode,ctx)==(mode==mx.DUAL or (mode=='speed2' and ctx>8192)),'profile')
            need(mod.memory_limits(mode)==((80,82) if mode==mx.DUAL else svc.memory_limits(mode)),'limit')
            args=mod.tier_args(mode,ctx)
            if mode==mx.DUAL:need(args==['--diag-tier-ram','82','--diag-tier-vram','16'],'MX slots')
            elif mode==mx.SOLO:need(args==['--diag-tier-ram','72']+(['--diag-tier-vram','16'] if ctx==8192 else []),'stock')
            else:need(not args,'IQ1')
    print('PASS private launcher: 7 profiles x 2 contexts; prior aliases preserved',sha(private))

def publish():
    h.authorize('publish')
    need(h.AUDIT and SPEED and LONG and sha(stage/'audit/complete.json')==h.AUDIT and sha(stage/'speed/complete.json')==SPEED and sha(stage/'long/complete.json')==LONG,'unqualified release')
    private=stage/'p150_service.py';need(private.read_text()==source(),'private launcher drift')
    with (DEST.parent/'device.lock').open('a') as lock,(h.base/'T368/device.lock').open('rb') as legacy:
        for f in (lock,legacy):fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        h.authorize('publish');need(not os.path.lexists(DEST/'phase13'),'release already present')
        need(min(shutil.disk_usage(p).free for p in (DEST,svc.HOME))>61*2**30,'space')
        for mode in (*svc.IQ1_MODES,*mx.PINS):svc.artifacts(mode)[2]()
        data=json.loads((DEST/'pins.json').read_bytes())
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.phase13-') as temp:
            wd=Path(temp)/'v';wd.mkdir()
            for mode,pin in PINS.items():
                dest=wd/mode;shutil.copytree(stage/mode,dest,symlinks=True)
                need(tree(dest)=={**data['trees']['speed' if mode==mx.DUAL else 'ram'],'bin/basalt':pin},'tree')
                with (dest/'bin/basalt').open('rb') as f:os.fsync(f.fileno())
            (wd/'pins.json').write_text(json.dumps(dict(engines=PINS,audit=h.AUDIT,speed=SPEED,long=LONG,quality='deferred'),sort_keys=True)+'\n')
            sync_dir(wd);wd.rename(DEST/'phase13');sync_dir(DEST)
        shutil.copy2(service,stage/'prior-service.py');need(sha(stage/'prior-service.py')==ORIGINAL,'backup')
        atomic(private,ORIGINAL)

def atomic(src,before):
    with tempfile.TemporaryDirectory(dir=service.parent) as temp:
        target=Path(temp)/service.name;shutil.copyfile(src,target);target.chmod(service.stat().st_mode & 0o777)
        with target.open('rb') as f:os.fsync(f.fileno())
        need(sha(service)==before and sha(target)==sha(src),'launcher drift')
        target.replace(service);sync_dir(service.parent)

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['check']:check()
    elif sys.argv[1:]==['publish']:publish()
    elif sys.argv[1:]==['rollback']:
        h.authorize('rollback');prev=stage/'prior-service.py';need(sha(prev)==ORIGINAL,'rollback pin');atomic(prev,sha(stage/'p150_service.py'))
    else:raise ValueError('check|publish|rollback')
