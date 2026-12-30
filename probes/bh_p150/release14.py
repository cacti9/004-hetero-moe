"""Offline stage; only commit under an approved idle window after reviewing all T418 receipts."""
import os,sys,json,fcntl,shutil,types,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched14 as a
from matched14 import h,sha,need,svc,stage,bank,dual,DEST,service,ORIGINAL,CANDIDATE
from release13 import atomic,sync_dir
from install_p150 import tree,stamp
change=h.change
private=stage/'p150_service.py';target=DEST/'mxfp4_hot';release=DEST/'phase14'

def source():
    need(sha(service)==ORIGINAL,'launcher changed: rebase first')
    text=change(service.read_text(),a.prev.CANDIDATE,CANDIDATE)
    text=change(text,"    return DEST / (DUAL_BANK if mode in DUAL else BANK)","    if mode == native.DUAL:\n        return DEST / 'mxfp4_hot'\n    return DEST / (DUAL_BANK if mode in DUAL else BANK)")
    text=change(text,"        bin_mode = 'phase13/' + mode",f'''        if mode == native.DUAL:
            aligned = DEST / 'phase14/bank.json'
            watched[aligned] = stamp(aligned)
            need(sha(aligned) == '{a.SEAL}', 'T418 aligned bank seal')
            detail = json.loads(aligned.read_bytes())
            need(detail['source'] == '{a.BANK_RECEIPT}', 'T417 conversion receipt')
            data['files'].update({{'mxfp4_hot/'+k:v for k,v in detail['files'].items()}})
            bin_mode = 'phase14/' + mode
        else:
            bin_mode = 'phase13/' + mode''')
    return change(text,'shape = (p150_geometry13 if mode == native.DUAL else native).geometry(text, mode)',
                  'shape = p150_geometry13.geometry(text, mode, hot_start=17) if mode == native.DUAL else native.geometry(text, mode)')

def check():
    a.candidate(dual)[2]();private.write_text(source());mod=types.ModuleType('offline14');mod.__file__=str(service)
    exec(compile(private.read_text(),str(private),'exec'),vars(mod))
    for mode in (*svc.IQ1_MODES,*svc.native.PINS):
        need(mod.bank_path(mode)==(target if mode==dual else svc.bank_path(mode)),'bank choice')
        for ctx in (8192,262144):
            need(mod.tier_args(mode,ctx)==svc.tier_args(mode,ctx) and mod.model_alias(mode)==svc.model_alias(mode) and mod.memory_limits(mode)==svc.memory_limits(mode),'profile changed')
    need(mod.CAP_PINS=={**svc.CAP_PINS,dual:CANDIDATE},'runtime pin')
    print('PASS T418 offline 7 modes x 2 contexts',sha(private))

def publish():
    h.authorize('publish');need(private.read_text()==source(),'staged launcher drift')
    receipts={'audit':a.AUDIT,'speed':a.SPEED,'long':a.LONG}
    for label,d in receipts.items():need(d and sha(stage/label/'complete.json')==d,'unreviewed '+label)
    with (DEST.parent/'device.lock').open('a') as lock,(a.base/'T368/device.lock').open('rb') as legacy:
        for f in [lock,legacy]:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        h.authorize('publish');svc.health(dual,pre=True);a.candidate(dual)[2]()
        for mode in (*svc.IQ1_MODES,*svc.native.PINS):svc.artifacts(mode)[2]()
        need(not os.path.lexists(target) and not os.path.lexists(release) and bank.stat().st_dev==DEST.stat().st_dev,'fresh same volume')
        need(shutil.disk_usage(DEST).free>=210*2**30 and shutil.disk_usage(svc.HOME).free>=61*2**30,'space')
        shutil.copy2(service,stage/'prior-service.py');need(sha(stage/'prior-service.py')==ORIGINAL,'backup')
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.phase14-') as temp:
            wd=Path(temp)/'v';wd.mkdir();shutil.copytree(stage/dual,wd/dual,symlinks=True)
            shutil.copyfile(stage/'bank.json',wd/'bank.json');shutil.copyfile(a.manifest,wd/'manifest.json')
            need(tree(wd/dual)==tree(stage/dual) and sha(wd/'bank.json')==a.SEAL and sha(wd/'manifest.json')==a.BANK_RECEIPT,'release tree')
            (wd/'pins.json').write_text(json.dumps(dict(engine=CANDIDATE,bank=a.SEAL,**receipts,quality='deferred'),sort_keys=True)+'\n')
            for p in wd.rglob('*'):
                if p.is_file() and not p.is_symlink():
                    with p.open('rb') as f:os.fsync(f.fileno())
            sync_dir(wd);wd.rename(release);sync_dir(DEST)
        # Rename only the directory, preserving both pinned file identities.
        bank.rename(target);sync_dir(bank.parent);sync_dir(DEST)
        for n,s in json.loads((release/'bank.json').read_bytes())['files'].items():need(stamp(target/n)==s,'bank changed on move')
        mod=types.ModuleType('staged14');mod.__file__=str(service);exec(compile(private.read_text(),str(private),'exec'),vars(mod))
        for ctx in (8192,262144):mod.artifacts(dual,ctx)[2]()
        h.authorize('publish');atomic(private,ORIGINAL)
        print('PASS published',sha(service),sha(release/'pins.json'))

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['check']:check()
    elif sys.argv[1:]==['publish']:publish()
    elif sys.argv[1:]==['rollback']:
        h.authorize('rollback');prior=stage/'prior-service.py';need(sha(prior)==ORIGINAL,'rollback pin');atomic(prior,sha(private))
    else:raise ValueError('check|publish|rollback')
