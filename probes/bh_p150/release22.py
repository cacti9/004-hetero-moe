"""Stage, qualify and atomically select a stripe overlay; never overwrite the unstriped trees."""
import os,json,shutil,sys,tempfile,time,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched22 as m,control22 as control,release13,release18
import p150_stripe as stripe
from matched22 import c,h,d,stage,svc,sha,need,change,DEST,table18
from install_p150 import tree,sync_dir
service=Path(svc.__file__);backup=stage/'prior-service.py';private=stage/'p150_service.py';dest=DEST/'phase22'

def source():
    need(sha(service)==m.SERVICE,'launcher drift')
    text=change(service.read_text(),'import p150_stq as stq','import p150_stq as stq\nimport p150_stripe as stripe')
    text=change(text,'        pin = stq.PINS[mode]', '''        pin = stq.PINS[mode]
        if mode == stq.DUAL:
            stripe.watch(watched, HOME_FS)
            bin_mode, pin = stripe.RUNTIME, stripe.PIN''')
    text=change(text,"            need(len(cards)==text.count('BH bound slot=')",'''            stripe.descriptors(paths)
            need(text.count('STQ22 DIRECT records=7680 alignment=4096') == 1, 'STQ direct routing')
            need(len(cards)==text.count('BH bound slot=')''')
    text=change(text,'    if peer:\n        env.update(','''    if mode == stq.DUAL:
        env['BASALT_STQ_STRIPE'] = str(stripe.DATA)
    if peer:
        env.update(''')
    text=change(text,'    journal()\n    floor = memory_limits(mode)', '''    journal()
    if mode == stq.DUAL:
        stripe.storage_health(check_aer)
    floor = memory_limits(mode)''')
    return change(text,"                    need(str(pack) in paths, 'STQ descriptor drift')",'''                    need(str(pack) in paths, 'STQ descriptor drift')
                    if mode == stq.DUAL:
                        stripe.descriptors(paths)''')

def stage_service():
    code=source();module=types.ModuleType('staged22');module.__file__=str(private)
    exec(compile(code,str(private),'exec'),vars(module))
    need(set(module.active_modes())==set(svc.active_modes()) and module.CANARY_RELEASED,'active profiles')
    for mode in module.active_modes():
        if mode==c.DUAL:continue
        for ctx in (8192,262144):module.artifacts(mode,ctx)[2]()
    return module,code

def admission():
    # The operator selected the complete T437 pair, not the interrupted thermal control.
    need(stripe.APPROVAL=='86517e4b-a670-480b-8285-73dc7e622431' and stripe.BASELINE==m.BASELINE and
         sha(stage/'parked.json')=='5f2c62d716450c69aecd33f77ca515ab1c7e2f47fc5568be9d89085a9300f1df','decision')
    need(stripe.AUDIT==m.AUDIT and sha(stage/'long/complete.json')==stripe.LONG==control.LONG and stripe.PIN==m.ELF and stripe.SEAL_SHA==d.SEAL,'receipts')
    m.compare('audit');m.compare('long')
    new=m.parse('long');old=m.parse('long',True)
    for a,b in zip(old,new,strict=True):
        x,y=map(table18.t.speed,(a,b));need(y['warm']>x['warm'] and y['total_s']<x['total_s'],'not a clean directional win')

def authorized():
    p=stage/'permit';need(not (stage/'closed.json').exists() and p.stat().st_mode&0o777==0o600 and d.stamp(p)[2]<300,'gate closed')
    row=json.loads(p.read_bytes());need(row==dict(label='release',elf=stripe.PIN,mailbox=stripe.APPROVAL,until=row['until']) and 100<row['until']-time.time()<=1000,'expired')
    h.inactive();d.health();svc.health(c.DUAL,pre=True);need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')

def publish():
    authorized();admission();module,code=stage_service()
    with svc.canary.exclusive():
        authorized();verify=m.candidate(c.DUAL)[2];verify();need(not any(os.path.lexists(p) for p in (backup,private,dest)),'fresh overlay')
        shutil.copy2(service,backup);private.write_text(code);need(sha(backup)==m.SERVICE and code==source(),'source')
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.stage22-') as tmp:
            path=Path(tmp)/'phase22';path.mkdir(mode=0o700)
            shutil.copytree(m.b.runtime,path/c.DUAL,symlinks=True);need(tree(path/c.DUAL)==tree(m.b.runtime),'runtime tree')
            shutil.copyfile(d.receipt,path/stripe.SEAL.name);need(sha(path/stripe.SEAL.name)==d.SEAL,'stripe copy')
            d.write(stripe.commit(),path/stripe.ACTIVE.name);verify();path.rename(dest);sync_dir(DEST)
        for ctx in (8192,262144):
            exe,pack,check=module.artifacts(c.DUAL,ctx);check();need(sha(exe)==m.ELF and pack==d.source,'staged STQ')
        authorized();verify();release13.atomic(private,m.SERVICE);print('Published',sha(service))

def rollback():
    with svc.canary.exclusive():
        h.inactive();need(sha(service)==sha(private) and sha(backup)==m.SERVICE,'source drift')
        release13.atomic(backup,sha(private));print('restored',sha(service))

def smoke():
    need(sha(service)==sha(private),'launcher');fn=release18.smoke_fn();out=stage/'smoke';out.mkdir(mode=0o700)
    for ctx in (262144,8192):
        authorized();deadline=time.monotonic()+120
        while max(int(f.read_text()) for f in Path('/sys/class/nvme').glob('nvme*/hwmon*/temp*_input'))>=65000:
            need(time.monotonic()<deadline,'NVMe not cool');time.sleep(2);authorized()
        svc.check_port(18948);exe,pack,verify=svc.artifacts(c.DUAL,ctx);need(sha(exe)==stripe.PIN and pack==d.source,'active STQ')
        fn(c.DUAL,(svc.binding.A,svc.binding.B),out,ctx);verify();authorized()
        result=json.loads((out/f'{c.DUAL}-{ctx}.json').read_bytes());session=Path(result['session']);text=svc.engine_log(session)
        need(text.count('STQ22 DIRECT records=7680 alignment=4096')==1 and 'STQ22 BYTES' in text and 'BH DIFFER' not in text,'stripe startup')
        front=(session/'service.log').read_text();need(f'weights  loaded, ctx={ctx} images=on' in front and f'{c.ALIAS}  ctx={ctx} ' in front,'vision')
        need(front.count('BH parked all opened cards; canary elapsed=')==1 and
             all(front.count('Canary card='+k+' serial='+v)==1 for k,v in svc.canary.CARDS.items()) and
             front.index('canary elapsed=')<front.index('weights  loaded'),'automatic KAT')
        print('PASS STQ22',ctx,svc.stq.geometry(text,c.DUAL))

if __name__=='__main__':
    os.umask(0o077);{'check':stage_service,'publish':publish,'rollback':rollback,'smoke':smoke}[sys.argv[1]]()
