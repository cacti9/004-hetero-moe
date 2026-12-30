"""Host-local deployment. Peer migrations require prior pins and both device locks."""
import tempfile
import fcntl,hashlib,json,os,shutil,stat,subprocess as sp,sys
from pathlib import Path
LAB=Path(__file__).resolve().parents[1]
HOME=Path.home(); DEST=HOME/'ResourceVol/p150-serving/v1'
MODES={'speed':('T388','9ec73f278c7d29522f1ad94815cc108de8233eb17eca24e5e1664ed3613c0791'),
       'ram':('T392','d7799f46d4e96912edf47f63bf95146ea4f25449eec8cc6697de6841613fddf2'),
       'iq2':('T394','550d8a88daea3af981b53d48dea8f8e89f05a4c45ba57febda19fcc48c0048ce')}
SERIAL_PINS={
    'speed':'1cffe3ce06a194d286cc6cc89a6c56b037f7b8ae0ebbc04fd69f385fad84733b',
    'ram':'282cb1a84572a95461e210178665e94a2c847f5914f18b8804a3dbae09c34331',
    'iq2':'26f25b30c676a9212a54afd2d130d33cf22c8e045e8441040764b79fdf536721',
}
DUAL={'speed2':'speed','ram2':'ram','iq2-dual':'iq2'}
DUAL_PINS={
    'speed2':'21d2f628f1418241703c40608c0e2e5b4173d5315a5334b9133028e1fb1abe1c',
    'ram2':'076f72e17410dc7baed2f60ca079d8d10da1d46b8b40bbe0a4f3b1eab325618e',
    'iq2-dual':'90957110e3a927f317bd9d81c5b7ceb69796b383329cbcf2d632115d1ba6ffeb',
}
FAST_PINS={
    'speed':'54a3f1a5f2d3dcd14897c7ee4030803304cbdf7983aae8d2e0e8dde231287c03',
    'ram':'86fa6e648715be88c77b7518720f797380c5f68251554f19894385295014007e',
    'iq2':'727ec80a8c693f5c4cbe0d4552d2beb198408bc9e33ac37b40a67cfb9f4d18b4',
    'speed2':'2d4e729cf6861366854ea4d147503f4f529d69dbfb87c0d0119ce5a738211728',
    'ram2':'9e30b6ac53c9fefeb6d9e810a987486780c5212facc08cbc001e54c30652c168',
    'iq2-dual':'106aefc80df17158fee470964a3ed8f801e29b38ce42f07e649a811018ae12f1',
}
FAST_AUDITS={'T404':'6024991b524e282e401dd43677efb6e3440b0ea1b5c5b9c959ce0c5270eedacb',
             'T407':'fcef84287310c2fccc4a38e749fb9f88c685717783514d04a70207c45fd09614'}
FAST_COMMIT=(json.dumps(dict(audits=FAST_AUDITS,engines=FAST_PINS),sort_keys=True)+'\n').encode()
LITE='ram2-lite'
LITE_SHA='7723528884a7dacc694e64bb0f1a83dd229a91427de55e95c29eb523b2d979d5'
DUAL_BANK='T400/dual_hot/'
DUAL_RECEIPT='a4aa62eb79fc1b0c1535f5cfd96543cb61bd69b7ac3833c44e6d273ae1967bd0'
DUAL_MANIFEST='06b613e6c591bfb80d8639e9c6f02bed791651f281be66b2857825a9a93d8a0a'
STOCK='iq2-stock'
STOCK_SHA='303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422'
MANIFEST='f288059e636bc6e6e3f842ab2199910af4886a1502ba6306ed8abb1ec3ada0ca'
IQ1='DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
IQ2='DeepSeek-V4.1-Flash-1214-UD-IQ2_XXS-IQ4NL.basalt'
BANK='T384/fp4_hot/'
PINS={IQ1:'8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae',
      IQ2:'12e361b4c3b134e1b1fca554b26166f271b6867d28715b6b77f784f826d8e3e0',
      BANK+'ids.bin':'9fd134de5687205139b18d497f2c80d9d954dbb650724662b66089c191089b00',
      BANK+'bank.bin':'2829a3b9f5f4c816c87910b788ef13ca23b4b63bf1d18702b8769f394c559cc3'}

# Earlier manifests remain immutable build receipts. Only published active modes are serveable.
IQ1_MODES=('speed','ram','speed2','ram2',LITE)
IQ1_ACTIVE=(json.dumps({'engines':{m:(LITE_SHA if m==LITE else FAST_PINS[m]) for m in IQ1_MODES},
                       'models':{IQ1:PINS[IQ1]}},sort_keys=True)+'\n').encode()

def need(ok,msg):
    if not ok:raise RuntimeError(msg)

def stamp(p):
    s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1 and p.resolve()==p and not s.st_mode&0o022,'unexpected file '+str(p))
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def tree(root):
    result={}
    for p in sorted(root.rglob('*')):
        key=str(p.relative_to(root))
        if p.is_symlink():result[key]='link:'+os.readlink(p)
        elif not p.is_dir():result[key]=sha(p)
    return result

def stock_tree(data):
    # T041 and T388 share byte-identical frontend, assets and profiles.
    return {**data['trees']['speed'], 'bin/basalt':STOCK_SHA}


def add_stock():
    """Extend v1 in place. Do not touch the payloads or change the original pins."""
    os.umask(0o077)
    target=DEST/STOCK
    stage=DEST/'.staging-stock'
    pins=DEST/'pins.json'
    need(sha(pins)==MANIFEST and not os.path.lexists(target),'wrong deployment or stock already installed')
    expected=stock_tree(json.loads(pins.read_bytes()))
    stage.mkdir(mode=0o700)
    for name,digest in expected.items():
        src=LAB/'.scratch/T041'/name
        need(not src.is_symlink() and sha(src)==digest,'T041 drift: '+name)
        dst=stage/name
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy(src,dst)
    need(tree(stage)==expected,'stock runtime mismatch')
    stage.rename(target)
    print('Installed',target,'T041 SHA-256',STOCK_SHA)


def serial_upgrade():
    """Idempotent T398 migration; every installed ELF is either the verified old or new one."""
    os.umask(0o077)
    pins=DEST/'pins.json'
    need(sha(pins)==MANIFEST,'unknown deployment')
    manifest=json.loads(pins.read_bytes())
    with (DEST.parent/'device.lock').open('a') as lock, (LAB/'.scratch/T368/device.lock').open('rb') as old:
        for h in (lock,old):fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for mode,digest in SERIAL_PINS.items():
            exe=DEST/mode/'bin/basalt'
            stamp(exe)
            current=sha(exe)
            need(current in (MODES[mode][1],digest) and tree(DEST/mode)=={**manifest['trees'][mode],'bin/basalt':current},'runtime drift: '+mode)
            need(sha(LAB/'.scratch/T398'/mode)==digest,'relink drift')
        for mode,digest in SERIAL_PINS.items():
            exe=DEST/mode/'bin/basalt'
            if sha(exe)==digest:continue
            tmp=DEST/('.serial-'+mode)
            with tmp.open('xb') as dst, (LAB/'.scratch/T398'/mode).open('rb') as src:
                shutil.copyfileobj(src,dst)
            tmp.chmod(0o700)
            need(sha(tmp)==digest,'bad staged serial ELF')
            tmp.replace(exe)
            print('Serial upgrade:',mode,digest)


def add_dual():
    os.umask(0o077)
    need(sha(DEST/'pins.json')==MANIFEST,'wrong deployment')
    orig=json.loads((DEST/'pins.json').read_bytes())
    src=LAB/'.scratch'/DUAL_BANK
    need(sha(src/'manifest.json')==DUAL_RECEIPT and (LAB/'.scratch/T399/passed').exists(),'qualification or bank')
    manifest=json.loads((src/'manifest.json').read_bytes())
    need(shutil.disk_usage(DEST).free>125*2**30,'space')
    stage=DEST/'.stage-dual'
    with (DEST.parent/'device.lock').open('a') as lock, (LAB/'.scratch/T368/device.lock').open('rb') as old:
        for h in (lock,old):fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for k in [*DUAL,'T400','dual-pins.json']:need(not os.path.lexists(DEST/k),'already installed '+k)
        stage.mkdir(mode=0o700)
        for mode,single in DUAL.items():
            shutil.copytree(DEST/single,stage/mode,symlinks=True)
            exe=stage/mode/'bin/basalt'
            need(not exe.is_symlink() and sha(exe)==SERIAL_PINS[single],'invalid single binary')
            shutil.copyfile(LAB/'.scratch/T401'/single/'basalt',exe)
            need(tree(stage/mode)=={**orig['trees'][single],'bin/basalt':DUAL_PINS[mode]},'wrong dual runtime')
        (stage/DUAL_BANK).mkdir(parents=True)
        files={}
        for key in ('ids','bank'):
            name=key+'.bin';dst=stage/DUAL_BANK/name
            before=stamp(src/name)
            sp.run(['cp','--reflink=always','--',src/name,dst],check=True)
            dst.chmod(0o400)
            need(sha(dst)==manifest[key] and stamp(src/name)==before,'bank drift')
            files[DUAL_BANK+name]=stamp(dst)
        (stage/'dual-pins.json').write_text(json.dumps(dict(files=files,source=DUAL_RECEIPT),sort_keys=True))
        for k in [*DUAL,'T400','dual-pins.json']:(stage/k).rename(DEST/k)
        stage.rmdir()
        print('Dual manifest',sha(DEST/'dual-pins.json'))


def sync_dir(path):
    fd=os.open(path,os.O_DIRECTORY|os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)


def publish_fast(stage,targets):
    """One launcher-visible commit. Caller owns the peer locks and validated all staged files."""
    commit=DEST/'fast-pins.json'
    need(not os.path.lexists(commit),'already committed')
    with (stage/'commit').open('xb') as f:
        f.write(FAST_COMMIT);f.flush();os.fsync(f.fileno())
    try:
        for mode,path in targets.items():
            (stage/mode).replace(path)
            sync_dir(path.parent)
        for mode,pin in FAST_PINS.items():need(sha(DEST/mode/'bin/basalt')==pin,'publish drift: '+mode)
        (stage/'commit').replace(commit)
    except BaseException:
        if not os.path.lexists(commit):
            for mode,path in targets.items():
                if not (stage/mode).exists():
                    (stage/('old-'+mode)).replace(path)
                    sync_dir(path.parent)
        raise
    sync_dir(DEST)


def fast_upgrade():
    """Install only the six T407 ELFs. An interrupted uncommitted set is resumable."""
    os.umask(0o077)
    src=LAB/'.scratch';old_pins={**SERIAL_PINS,**DUAL_PINS}
    need(old_pins.keys()==FAST_PINS.keys() and DEST.resolve()==DEST,'layout')
    with (DEST.parent/'device.lock').open('a') as lock,(src/'T368/device.lock').open('rb') as legacy:
        for h in (lock,legacy):fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(sha(DEST/'pins.json')==MANIFEST and sha(DEST/'dual-pins.json')==DUAL_MANIFEST,'deployment drift')
        data=json.loads((DEST/'pins.json').read_bytes())
        need(tree(DEST/STOCK)==stock_tree(data) and tree(DEST/'venv')==data['trees']['venv'],'stock or venv drift')
        need(shutil.disk_usage(DEST).free>63*2**30,'staging space')
        for task,pin in FAST_AUDITS.items():
            receipt=src/task/'audit/complete.json'
            need(sha(receipt)==pin,'missing loader audit: '+task)
            run,=json.loads(receipt.read_bytes())['runs']
            if task=='T407':
                need(run['exe']==FAST_PINS['speed2'] and run['images']==80 and run['words']==4800 and
                     run['exact'] and not run['stats']['drops'] and run['snapshots']['ready']['at']-run['start']<=62700000000,'twin gate')
        commit=DEST/'fast-pins.json'
        committed=os.path.lexists(commit)
        if committed:
            stamp(commit);need(commit.read_bytes()==FAST_COMMIT,'unknown fast deployment')
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.stage-fast-') as folder:
            stage=Path(folder);targets={}
            for mode,pin in FAST_PINS.items():
                path=DEST/mode/'bin/basalt';stamp(path);before=sha(path)
                expected={**data['trees'][DUAL.get(mode,mode)],'bin/basalt':before}
                need(before in (old_pins[mode],pin) and tree(DEST/mode)==expected,'runtime drift: '+mode)
                if before==pin:continue
                need(not committed,'committed binary mismatch: '+mode)
                candidate=src/'T407'/('twin' if mode in DUAL else 'fast')/mode/'runtime/bin/basalt'
                for orig,name,digest in ((candidate,mode,pin),(path,'old-'+mode,before)):
                    stamp(orig);tmp=stage/name
                    with orig.open('rb') as inp,tmp.open('xb') as out:
                        shutil.copyfileobj(inp,out);out.flush();os.fchmod(out.fileno(),0o700);os.fsync(out.fileno())
                    need(sha(tmp)==digest,'staged ELF drift: '+name)
                targets[mode]=path
            if not committed:publish_fast(stage,targets)
        print('Fast peers committed:',sha(commit))


def add_lite():
    """Add a new sibling runtime by rename. Never rewrite a T407 pin or payload."""
    os.umask(0o077)
    src=LAB/'.scratch/T408';dest=DEST/LITE
    with (DEST.parent/'device.lock').open('a') as lock,(LAB/'.scratch/T368/device.lock').open('rb') as legacy:
        for f in (lock,legacy):fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(DEST.resolve()==DEST and not os.path.lexists(dest),'unexpected deployment or lite already present')
        need(shutil.disk_usage(DEST).free>61*2**30,'staging space')
        need(sha(DEST/'pins.json')==MANIFEST and sha(DEST/'dual-pins.json')==DUAL_MANIFEST and
             (DEST/'fast-pins.json').read_bytes()==FAST_COMMIT,'deployment drift')
        data=json.loads((DEST/'pins.json').read_bytes())
        need(tree(DEST/'ram2')=={**data['trees']['ram'],'bin/basalt':FAST_PINS['ram2']},'T407 ram2 drift')
        for label,seal,count in [('audit','1fdc4efa9d71ed15868c52a73e2b15b35b7c45e96f60a3e5ccf5673451eed87f',1),
                                 ('bench','a100053f254755fbf03dedd1d00684d1e5bd2451d0b1b6b5ab63a577834c9569',2)]:
            receipt=src/label/'complete.json'
            need(sha(receipt)==seal,'unverified '+label)
            runs=json.loads(receipt.read_bytes())['runs']
            need(len(runs)==count and all(r['exe']==LITE_SHA and r['arm']==LITE and r['argv'][-3]=='39.50' and
                 r['stats']['tier']['ram']==141 and not r['stats']['drops'] for r in runs),'lite gate')
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.stage-lite-') as folder:
            runtime=Path(folder)/LITE
            shutil.copytree(DEST/'ram2',runtime,symlinks=True)
            exe=runtime/'bin/basalt';stamp(exe)
            shutil.copyfile(src/'runtime/bin/basalt',exe);exe.chmod(0o700)
            need(tree(runtime)=={**data['trees']['ram'],'bin/basalt':LITE_SHA},'lite tree mismatch')
            with exe.open('rb') as f:os.fsync(f.fileno())
            runtime.rename(dest);sync_dir(DEST)
        print('Added',dest,LITE_SHA)


def add_native():
    """Publish both independent runtimes, then the active manifest. No weight copies."""
    import p150_native as mx, p150_service as svc
    os.umask(0o077);src=LAB/'.scratch';receipt=src/'T410/receipt.json'
    with (DEST.parent/'device.lock').open('a') as lock,(src/'T368/device.lock').open('rb') as legacy:
        for f in (lock,legacy):fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(svc.command('systemctl','--user','show','-p','ActiveState','--value','p150-daily.service')=='inactive','daily active')
        need(DEST.resolve()==DEST and min(shutil.disk_usage(p).free for p in (DEST,HOME))>61*2**30,'destination or space')
        active=DEST/'native-active.json';manifest=mx.commit()
        need(not os.path.lexists(active),'already published')
        guards=[svc.artifacts(m)[2] for m in IQ1_MODES]
        mx.watch_parts(receipt,svc.HOME_FS)
        need(sha(src/'T411/audit/complete.json')==mx.AUDIT and sha(src/'T412/fixed/complete.json')==mx.FIXED,'parity')
        # §0L: the interrupted T391 traces are not release evidence.
        path=src/'T412/speed/complete.json'
        need(mx.BENCH['quality']=='deferred' and sha(path)==mx.BENCH['speed'],'unverified speed release')
        runs=json.loads(path.read_bytes())['runs']
        need([r['arm'] for r in runs]==[mx.SOLO,mx.DUAL,mx.DUAL,mx.SOLO],'cohort')
        for r in runs:
            need(r['exe']==mx.PINS[r['arm']] and tuple(r['shape'])==mx.SHAPE and not r['stats']['drops'] and
                 len(r['rows'])==17 and r['argv'][-3]=='59.50','native gate')
        template=json.loads((DEST/'pins.json').read_bytes())['trees']['speed']
        with tempfile.TemporaryDirectory(dir=DEST,prefix='.native-') as folder:
            stage=Path(folder)
            for mode,pin in mx.PINS.items():
                target=DEST/mode;expected={**template,'bin/basalt':pin}
                if not os.path.lexists(target):
                    runtime=stage/mode;shutil.copytree(src/'T411'/mode,runtime,symlinks=True)
                    need(tree(runtime)==expected,'native staging drift')
                    with (runtime/'bin/basalt').open('rb') as f:os.fsync(f.fileno())
                    runtime.rename(target)
                need(target.resolve()==target and tree(target)==expected,'native runtime drift')
            record=DEST/'native-pack.json'
            if not os.path.lexists(record):
                shutil.copyfile(receipt,stage/record.name);(stage/record.name).rename(record)
            mx.watch_parts(record,svc.HOME_FS)
            with record.open('rb') as f:os.fsync(f.fileno())
            for guard in guards:guard()
            sync_dir(DEST)
            with (stage/active.name).open('xb') as f:f.write(manifest);f.flush();os.fsync(f.fileno())
            (stage/active.name).rename(active);sync_dir(DEST)
        print('Added native modes',sha(active))


def install():
    os.umask(0o077);src=LAB/'.scratch';dest=DEST;stage=dest.with_name('staging-v1')
    need(not os.path.lexists(dest) and dest.resolve()==dest and shutil.disk_usage(HOME/'ResourceVol').free>70*2**30,'destination exists or low space')
    stage.mkdir(mode=0o700,parents=True);(stage/BANK).mkdir(parents=True);locks=[]
    for f in ('T368/device.lock','T050/download.lock','T393/download.lock'):
        h=(src/f).open('rb');fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB);locks.append(h)
    for mode,(task,pin) in MODES.items():
        lines=(src/task/'start.sha256').read_text().splitlines();need(lines,'empty build manifest')
        for line in lines:
            h,path=line.split(None,1);need(sha(LAB/path)==h,'changed '+path)
        runtime=stage/mode;runtime.mkdir()
        for name in ('bin','data','assets','serve','tools','docs','LICENSE','README.md','THIRD_PARTY_LICENSES','pyproject.toml','uv.lock'):
            p=src/task/name
            if p.is_dir():shutil.copytree(p,runtime/name,symlinks=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            else:shutil.copyfile(p,runtime/name)
        need(sha(runtime/'bin/basalt')==pin,'ELF mismatch')
    shutil.copytree(src/'T042/venv',stage/'venv',symlinks=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for k in PINS:
        if k==IQ2:continue
        orig=src/('T050/'+k if k==IQ1 else k);p=stage/k
        before=stamp(orig);sp.run(['cp','--reflink=always','--',orig,p],check=True);need(stamp(orig)==before,'source changed')
        p.chmod(0o400)
    files={}
    for k,pin in PINS.items():
        p=HOME/'p150-iq2'/k if k==IQ2 else stage/k
        before=stamp(p);print('Checking',k,flush=True);need(sha(p)==pin and stamp(p)==before,'payload mismatch')
        files[k]=before
    data=dict(files=files,python=sha(Path('/usr/bin/python3')),trees={k:tree(stage/k) for k in (*MODES,'venv')})
    (stage/'pins.json').write_text(json.dumps(data,sort_keys=True));stage.rename(dest)
    for k in files:need(stamp(HOME/'p150-iq2'/k if k==IQ2 else dest/k)==files[k],'stamp after install')
    print('Installed',dest,'manifest',sha(dest/'pins.json'),flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--install']:install()
    elif sys.argv[1:]==['--add-stock']:add_stock()
    elif sys.argv[1:]==['--serial-upgrade']:serial_upgrade()
    elif sys.argv[1:]==['--add-dual']:add_dual()
    elif sys.argv[1:]==['--fast-upgrade']:fast_upgrade()
    elif sys.argv[1:]==['--add-lite']:add_lite()
    elif sys.argv[1:]==['--add-native']:add_native()
    else:raise SystemExit('usage: install_p150.py --install | --add-stock | --serial-upgrade | --add-dual | --fast-upgrade | --add-lite | --add-native')
