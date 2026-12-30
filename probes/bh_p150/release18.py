"""T436 additive deployment. 'check' stages privately, never starts a service."""
import fcntl,inspect,json,os,shutil,subprocess as sp,sys,tempfile,time,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched18 as h, smoke9, table18
from matched18 import c,need,sha,DEST,change,stage,svc
import p150_stq as stq
from install_p150 import tree,sync_dir
from release13 import atomic
service=Path(svc.__file__);private=stage/'p150_service.py';prior=stage/'prior-service.py'
legacy_modes=(*svc.IQ1_MODES,*svc.native.PINS)

def source():
    need(sha(service)==h.SERVICE,'launcher drift')
    s=change(service.read_text(),'import p150_hybrid as hybrid','import p150_hybrid as hybrid\nimport p150_stq as stq\nDUAL[stq.DUAL] = \'speed\'')
    s=change(s,'def select_cards(mode):\n    if mode == STOCK:', 'def select_cards(mode):\n    if mode in (STOCK, stq.SOLO):')
    s=change(s,'if mode != STOCK:', 'if mode not in (STOCK, stq.SOLO):',2)
    s=change(s,'peer = mode != STOCK','peer = mode not in (STOCK, stq.SOLO)')
    s=change(s,"'stopped' if mode == STOCK else", "'stopped' if mode in (STOCK, stq.SOLO) else")
    s=change(s,"'Stock server stopped.' if mode == STOCK else", "'Stock server stopped.' if mode in (STOCK, stq.SOLO) else")
    s=change(s,'if mode in (native.DUAL, hybrid.MODE):','if mode in (native.DUAL, hybrid.MODE) or mode in stq.PINS:')
    s=change(s,"    need(mode in IQ1_MODES or mx or mode == hybrid.MODE,", "    is_stq = mode in stq.PINS\n    if is_stq:\n        need(max_context in (8192, 262144), 'STQ context must be 8192 or 262144')\n    need(mode in IQ1_MODES or mx or is_stq or mode == hybrid.MODE,")
    s=change(s,"single = 'speed' if mx else", "single = 'speed' if mx or is_stq else")
    s=change(s,'model = native.PARTS[0] if mx else DEST / IQ1','model = stq.PACK if is_stq else native.PARTS[0] if mx else DEST / IQ1')
    s=change(s,'    if mx:\n        published', '''    if is_stq:
        stq.watch(watched, RESOURCE_FS)
        pin = stq.PINS[mode]
    elif mx:
        published''')
    s=change(s,'payloads = {} if mx else','payloads = {} if mx or is_stq else')
    s=change(s,'def model_alias(mode):','def model_alias(mode):\n    if mode in stq.PINS:\n        return stq.ALIAS')
    s=change(s,'    text = engine_log(folder)\n    if mode == hybrid.MODE:', '''    text = engine_log(folder)
    if mode in stq.PINS:
        need(f'context {max_context} tokens ' in text, 'STQ context')
        stq.geometry(text, mode)
        if mode == stq.DUAL:
            need(len(cards)==text.count('BH bound slot=')==text.count('GRID id=')==2 and
                 all(b.log_line(i) in text and f'GRID id={i} usable=120 selected=120' in text for i,b in enumerate(cards)), 'STQ binding')
        return
    if mode == hybrid.MODE:''')
    s=change(s,'def tier_args(mode, context):', 'def tier_args(mode, context):\n    if mode in stq.PINS:\n        return stq.TIERS.copy()')
    s=change(s,'        args[-4:-4] = tier_args(mode, opts.max_context)', '''        args[-4:-4] = tier_args(mode, opts.max_context)
    elif mode in stq.PINS:
        args[-4:-4] = tier_args(mode, opts.max_context)''')
    s=change(s,'                paths = binding.check_fds(pids[0], cards)', '''                paths = binding.check_fds(pids[0], cards)
                if mode in stq.PINS:
                    need(str(pack) in paths, 'STQ descriptor drift')''')
    s=change(s,'    modes = IQ1_MODES + ', '    modes = IQ1_MODES + (tuple(stq.PINS) if stq.ACTIVE.is_file() else ()) + ')
    return change(s,'hybrid2 or native dual; native stock: 5090 only','hybrid2 or native/STQ dual; native/STQ stock: 5090 only')

def staged():
    m=types.ModuleType('test_stq_release');m.__file__=str(service)
    exec(compile(private.read_text(),str(private),'exec'),vars(m));return m

def check():
    need(stq.PINS==c.PINS and stq.PACK==c.s.dest and stq.AUDIT==h.AUDIT and stq.RECEIPT==c.RECEIPT and stq.ALIAS==c.ALIAS,'profile drift')
    private.write_text(source());m=staged()
    for mode in legacy_modes:
        need(svc.bank_path(mode)==m.bank_path(mode) and svc.model_alias(mode)==m.model_alias(mode) and svc.memory_limits(mode)==m.memory_limits(mode),'legacy profile')
    for mode in c.PINS:
        c.artifacts(mode)[2]()
        need(m.model_alias(mode)==c.ALIAS and m.memory_limits(mode)==(80,82),'profile')
        for ctx in (8192,262144):need(m.tier_args(mode,ctx)==c.options(mode,ctx)[-4:],'STQ flags')
    need(not m.select_cards(stq.SOLO) and m.bank_path(stq.DUAL)==c.BANK,'stock isolation or dual bank')
    for label in ('speed','stock','long'):
        for path in (stage/label).glob('*/run.json'):
            r=json.loads(path.read_bytes());text=svc.engine_log(path.parent)
            need(list(stq.geometry(text,r['arm']))==r['shape'],'live geometry')
            for old,new in [('RAM 140','RAM 141'),('copy slots filled','copy slots failed')]+([('conflicts=0','conflicts=1'),('130:','129:')] if r['arm']==c.DUAL else []):
                try:stq.geometry(text.replace(old,new,1),r['arm'])
                except (ValueError,RuntimeError):pass
                else:raise RuntimeError('bad geometry accepted: '+new)
    smoke_fn();print('PASS offline launcher',sha(private))

def approved(reserve):
    need(h.permit('long')-time.time()>=reserve,'insufficient hardware window');h.inactive();svc.health('speed2',pre=True);h.headroom('ADMIT',80)
    need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')

def publish():
    approved(300);need(private.read_text()==source(),'launcher drift');commit=stq.commit()
    import partial18
    need(stq.FIRST==(*partial18.PINS,partial18.TRACE),'first window drift')
    for label,pin in zip(('audit','stock','long'),(stq.AUDIT,stq.SPEED,stq.LONG),strict=True):
        need(sha(stage/label/'complete.json')==pin,'receipt '+label);runs=table18.verify(label)
        if label=='stock':
            stock,dual=[table18.summary([r for r in runs if r['arm']==mode]) for mode in (c.SOLO,c.DUAL)]
            need(dual['warm']>stock['warm'] and dual['total_s']<stock['total_s'],'no demonstrated win')
    with (DEST.parent/'device.lock').open('a') as lock,(h.base/'T368/device.lock').open('rb') as legacy:
        for f in [lock,legacy]:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        approved(300)
        for mode in legacy_modes:svc.artifacts(mode)[2]()
        for mode in c.PINS:c.artifacts(mode)[2]()
        names=[*c.PINS,stq.SEAL.name,stq.ACTIVE.name];need(not any(os.path.lexists(DEST/n) for n in names),'fresh STQ release required')
        shutil.copy2(service,prior);need(sha(prior)==h.SERVICE,'backup')
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.stq-') as tmp:
            p=Path(tmp)
            for mode in c.PINS:
                shutil.copytree(c.RUNTIME[mode],p/mode,symlinks=True);need(tree(p/mode)==tree(c.RUNTIME[mode]),'runtime staging')
            shutil.copyfile(h.base/'T430/receipt.json',p/stq.SEAL.name);need(sha(p/stq.SEAL.name)==stq.RECEIPT,'pack seal')
            (p/stq.ACTIVE.name).write_bytes(commit)
            for f in p.rglob('*'):
                if f.is_file() and not f.is_symlink():
                    with f.open('rb') as fd:os.fsync(fd.fileno())
            for n in names:(p/n).rename(DEST/n)
            sync_dir(DEST)
        m=staged()
        for mode in c.PINS:m.artifacts(mode)[2]()
        approved(260);atomic(private,h.SERVICE);print('PASS publish',sha(service),sha(stq.ACTIVE))

def rollback():
    with (DEST.parent/'device.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);h.inactive()
        need(sha(service)==sha(private) and sha(prior)==h.SERVICE and stq.ACTIVE.read_bytes()==stq.commit(),'release changed')
        atomic(prior,sha(private));print('restored',sha(service))

def smoke_fn():
    need(sha(Path(smoke9.__file__))=='96c5ef45ec9863e79ec642842cfc320b4bbb8b31df0cbfc4b4df9f64c2895819','smoke source')
    s=change(inspect.getsource(smoke9.smoke),'def smoke(mode,serials,out):','def smoke(mode,serials,out,ctx):')
    s=change(s,'expected=binding.resolve(serials)','expected=binding.resolve(serials) if serials else ()')
    s=change(s,"'--mode',mode,'--port',str(port)","'--mode',mode,'--port',str(port),'--max-context',str(ctx),'--vision','dynamic'")
    s=change(s,"model='basalt'",'model=svc.model_alias(mode)')
    s=change(s,'        ready=time.monotonic()-start',"        need(('model='+svc.model_alias(mode)+' ').encode() in buf,'alias')\n        ready=time.monotonic()-start")
    s=change(s,"(session/'parked').exists()","(session/('parked' if serials else 'stopped')).exists()")
    s=change(s,"text.count('BH parked all opened cards')==1", "text.count('BH parked all opened cards')==int(bool(serials))")
    s=change(s,'parked=True','parked=bool(serials),context=ctx,alias=svc.model_alias(mode)')
    s=change(s,"out/(mode+'.json')","out/(mode+'-'+str(ctx)+'.json')")
    g=dict(vars(smoke9),svc=svc);exec(compile(s,'smoke18','exec'),g);return g['smoke']

def smoke():
    need(sha(service)==sha(private),'launcher');fn=smoke_fn();out=stage/'smoke';out.mkdir(mode=0o700)
    for mode in (*legacy_modes,*c.PINS):
        approved(230);sp.run([h.here.parents[1]/'scripts/serve_p150.sh','--mode',mode,'--check'],check=True,timeout=45)
    for mode in (c.DUAL,c.SOLO):
        for ctx in (8192,262144):
            approved(90);exe,_,guard=svc.artifacts(mode,ctx);need(sha(exe)==c.PINS[mode],'image')
            fn(mode,(svc.binding.A,svc.binding.B) if mode==c.DUAL else (),out,ctx);guard();h.inactive();svc.health('speed2')
            r=json.loads((out/f'{mode}-{ctx}.json').read_bytes());text=svc.engine_log(Path(r['session']));stq.geometry(text,mode)
            front=(Path(r['session'])/'service.log').read_text()
            need(f'weights  loaded, ctx={ctx} images=on' in front and f'{stq.ALIAS}  ctx={ctx} ' in front and
                 'diag-tier-ram=140 diag-tier-vram=54 resident-budget=59.50GiB' in front, 'vision/profile')
            need(f'context {ctx} tokens ' in text and not any(x in text for x in ('BH BYTE','BH NOC','BH EXACT','BH DIFFER')),'diagnostics')
    print('PASS STQ smoke')

if __name__=='__main__':
    os.umask(0o077);{'check':check,'publish':publish,'smoke':smoke,'rollback':rollback}[sys.argv[1]]()
