"""T401/T402/T403: single-resident serving, fixed T363 dev, T389 speed and T391 quality."""
import sys,os,fcntl,time,json,secrets,subprocess as sp,re,resource,types
from pathlib import Path
here=Path(__file__).resolve().parent;lab=here.parents[1];base=lab/'.scratch'
sys.path[:0]=[str(lab/'scripts'),str(here)]
import p150_service as svc
from install_p150 import need,sha,DEST,DUAL,DUAL_PINS,SERIAL_PINS
from smoke9 import monitor
import p150_binding as b
labels={'audit':('T401','speed2'),'speed':('T402','speed2'),'ram':('T402','ram2'),'iq2':('T402','iq2-dual'),'quality':('T403','speed2')}
seals={'T389':'c623f0eaf945f9cb70f421401e4510979634ca73d89382707d08596c60373288','T395s':'1f292d98c7f4379e50c39840cd77834a4262de1e655b9952e551ef353d465533','T391':'c4e90ccda2c662edf8d2a12b4416af44f81fd950ccd0ace308ef47e9100af33b'}
AUDIT='fc7979aff070830845bf4d8c33b154663979daad7ebbb4bd8537c069e2b294e4'

def setup(label):
    global A,w,root,task,dual,single,ref,plan,pin,unit,dev,quality,schedule
    task,dual=labels[label];single=DUAL[dual];dev=label=='audit';quality=label=='quality'
    root=base/task/label;unit='p150-matched9.service'
    ref='T391' if quality else 'T395s' if single=='iq2' else 'T389'
    need(sha(base/ref/'start.sha256')==seals[ref],'reference seal')
    sp.run(['sha256sum','--quiet','-c',base/ref/'start.sha256'],cwd=lab,check=True)
    sys.path.insert(0,str(base/ref))
    import engine_a_guard as A,workload as w
    A.BUDGET='53.50' if single=='ram' else '59.50'
    plan=A.frozen() if dev else w.load();pin=A.FREEZE if dev else w.PIN
    schedule=[(dual,'dev' if dev else 'forward')] if dev or quality else [(single,'forward'),(dual,'forward'),(dual,'reverse'),(single,'reverse')]
    if quality:
        need(sha(base/'T390/freeze.sha256')=='ea89f9da130fc361a837971d1195dfb6ee1595991548eea83d1102f3467ba3df','T390')
        sp.run(['sha256sum','--quiet','-c',base/'T390/freeze.sha256'],cwd=lab,check=True)
    need(all(len(plan['plans'][order])==(5 if dev else 48 if quality else 17) for _,order in schedule),'plan length')

def audit_gate():
    if not dev:need(AUDIT and sha(base/'T401/audit/complete.json')==AUDIT,'live parity gate')

def details(text,mode):
    n=2 if mode==dual else 1
    need('BH shutdown failure' not in text and text.count('BH parked all opened cards')==1 and
         f'BH global layers=40 experts={1500*n} ' in text and 'BH DIFFER' not in text,'peer lifecycle')
    exact=[list(map(int,row)) for row in re.findall(r'BH EXACT pf=(\d) L=(\d+) T=(\d+) hits=(\d+) mask=(\d+) rows=(\d+)',text)]
    if dev:
        need(all(mask==6*t and rows>0 for pf,l,t,h,mask,rows in exact),'mask geometry')
        for layer in [0,19,20,39]:
            for kind in [0,1]:
                need(any(pf==kind and l==layer and 1<t<=2048 and 0<h<mask for pf,l,t,h,mask,rows in exact),'boundary mixed reduction')
            need(any(pf and l==layer and t>2048 and h==0 for pf,l,t,h,mask,rows in exact),'boundary fallback')
    else:need(not exact,'debug checks in benchmark')
    dup,=re.findall(r'BH dup replacements=(\d+) evictions=(\d+)',text)
    need(0<int(dup[0])<=int(dup[1]),'duplicate-first inactive')
    peer=[list(map(int,row)) for row in re.findall(r'BH card=(\d) prefill=(\d) calls=(\d+) pairs=(\d+) worker_us=(\d+) join_us=(\d+)',text)]
    need([(c,f) for c,f,*_ in peer]==[(c,f) for c in reversed(range(n)) for f in [0,1]] and all(p>=k>0 for c,f,k,p,*_ in peer),'peer counts')
    exp,=re.findall(r'BH exposure hot=1 decode=(\d+)/(\d+) prefill=(\d+)/(\d+) cutoff=(\d+)',text)
    dc,nd,pf,nf,cut=map(int,exp)
    need(0<dc<nd and 0<pf<=nf-cut and nd%240==0 and dc+pf==sum(t[3] for t in peer),'route accounting')
    chunks=re.findall(r'prefill chunk of (\d+) tokens(?:, (\d+) of them to layer (\d+))?:',text)
    sizes=[t for size,k,l in chunks for t in [int(size)]*int(l or 40)+[int(size)-int(k or 0)]*(40-int(l or 40))]
    need(nf==6*sum(sizes) and cut==6*sum(t for t in sizes if t>2048),'prefill accounting')
    logical=[[dc,pf]]
    if n==2:
        rows=re.findall(r'BH logical slot=(\d) decode=(\d+) prefill=(\d+)',text)
        logical=[[int(d),int(p)] for i,d,p in rows]
        need([i for i,*_ in rows]==['0','1'] and list(map(sum,zip(*logical)))==[dc,pf],'logical totals')
        for i,pair in enumerate(logical):need(min(pair)>0 and sum(pair)==sum(x[3] for x in peer if x[0]==i),'physical totals')
    return dict(exact=exact,peer=peer,logical=logical,exposure=list(map(int,exp)),dup=list(dup))

def one(i,mode,order,cg):
    sub=root/str(i);sub.mkdir(mode=0o700)
    all_cards=b.resolve((b.A,b.B));cards=svc.select_cards(mode)
    exe,pack,verify=svc.artifacts(mode)
    A.g.config.ENGINE=exe
    argv=A.argv_for(sub,pack);argv[argv.index('--python')+1]=str(DEST/'venv/bin/python')
    need(argv[0]==str(exe) and argv[2]==str(pack) and argv[-3]==A.BUDGET,'flags')
    env=A.pilot.env_for(sub);env.update(PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONPYCACHEPREFIX=str(sub/'bytecode'))
    need(env['CUDA_VISIBLE_DEVICES']==svc.GPU,'GPU')
    extra=dict(BASALT_BH_BANK=str(svc.bank_path(mode)),BASALT_BH_DUP='1',BASALT_BH_SERIALS=','.join(c.serial for c in cards))
    if dev:extra.update(BH_VERIFY='1',BH_DIAG='audit')
    svc.check_port(svc.PORT);svc.health(mode,pre=True,cards=cards)
    need(svc.psutil.virtual_memory().available>=74*svc.GIB,'headroom')
    for c in all_cards:svc.card_health(c,idle=True)
    need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')
    sensors=[next((c.pci/'hwmon').glob('hwmon*'))/'temp1_input' for c in all_cards]
    init=[c.heartbeat() for c in all_cards];last_h=init;last_time=time.monotonic()
    stock=types.SimpleNamespace(capture=svc.command,bdf=svc.GPU,psutil=svc.psutil)
    snaps={};rows={};raw=[];ids=None
    def observe():
        nonlocal last_h,last_time
        need(server.poll() is None,'server exited')
        pids=svc.health(mode,server,cards=cards);verify();b.verify(all_cards);A.g.sample(cg,'serial')
        if ids is not None:
            need(pids==[ids['engine']],'engine changed');b.check_fds(ids['engine'],cards)
        now=time.monotonic();hs=[c.heartbeat() for c in all_cards]
        if now-last_time>=2:
            need(all(y>x for x,y in zip(last_h,hs)),'heartbeat stalled');last_h=hs;last_time=now
        print('TT',*[int(svc.read(t)) for t in sensors],*hs,flush=True)
        return pids
    key=secrets.token_hex(32);auth=sub/'auth'
    with auth.open('x') as f:f.write(key+'\n')
    names=plan['plans'][order];watch=monitor(all_cards)
    with (sub/'server.log').open('x') as log:
        start=time.monotonic_ns()
        server=sp.Popen(argv,cwd=sub,env={**env,**extra},stdout=log,stderr=sp.STDOUT,start_new_session=True)
        try:
            deadline=time.monotonic()+420
            while time.monotonic()<deadline:
                pids=observe()
                if pids and svc.ready(server,key,svc.PORT):break
                time.sleep(2)
            else:raise TimeoutError('startup')
            ids=A.bound(server,stock,pack);svc.verify_engine(mode,sub,exe,pack,pids,cards)
            text=svc.engine_log(sub);tier=A.g.placements(text,A.flags())
            metrics=A.web('/metrics?format=prometheus',key);A.g.budget_metrics(metrics,A.flags(),tier)
            (sub/'metrics').write_text('\n'.join(x for x in metrics.splitlines() if x.startswith(('basalt_resident_budget_requested_bytes','basalt_ram_experts_bytes')))+'\n')
            print('READY',i,mode,tier,flush=True);observe();snaps['ready']=A.snapshot(server,stock,ids,pack)
            last=snaps['ready']['at']
            for j,name in enumerate(names):
                script=lab/'probes/engine_a/client.py' if dev else base/ref/'workload.py'
                client=sp.Popen([str(A.g.config.PYTHON),'-IB',str(script),order,str(j)],cwd=sub,env=env)
                try:
                    deadline=time.monotonic()+315
                    while client.poll() is None:
                        need(time.monotonic()<deadline,'response timeout');observe()
                        try:client.wait(timeout=1.5)
                        except sp.TimeoutExpired:pass
                    need(client.returncode==0,'failed stream '+name)
                finally:
                    if client.poll() is None:client.terminate();client.wait(timeout=6)
                data=(sub/f'{j:03}.json').read_bytes();r=json.loads(data);raw.append(w.sha(data))
                rows[name]=A.client.validate(plan['rows'][name],r)
                need(last<r['start_ns'],'request order');last=r['observed_end_ns']
                if name[0] in 'SL':snaps[name]=A.snapshot(server,stock,ids,pack)
                print('RECEIVED',i,j,flush=True)
            observe();snaps['last']=A.snapshot(server,stock,ids,pack)
        finally:
            if server.poll() is None:server.terminate()
            auth.unlink(missing_ok=True);server.wait(timeout=75);print('EXIT',i,server.returncode,flush=True)
            opened=watch();time.sleep(1);verify();svc.health(mode,cards=cards);b.verify(all_cards);A.g.sample(cg,'post')
            need(all(c.heartbeat()>v for c,v in zip(all_cards,init)),'heartbeat')
    need(server.returncode==0 and set(opened)=={c.serial for c in cards},'open/close')
    stats=A.check_logs(sub,rows);need(stats['tier']==tier and stats['drops']==0,'tier policy')
    need({(v['primary'],v['slots']) for v in stats['attachments']}==({(16,35)} if single=='iq2' else {(30,55)}),'dynamic attachments')
    text=svc.engine_log(sub);more=details(text,mode)
    record=dict(arm=mode,mode=order,argv=argv,ids=ids,start=start,end=time.monotonic_ns(),rows=rows,hashes=raw,stats=stats,snapshots=snaps,opens=opened,exe=sha(exe),**more)
    with (sub/'run.json').open('x') as f:json.dump(record,f,allow_nan=False)
    return record

def inside():
    cg=Path('/sys/fs/cgroup')/svc.read(Path('/proc/self/cgroup')).split('::/')[1]
    need(Path.cwd()==root and cg.name==unit and int(svc.read(cg/'memory.max'))==82*svc.GIB and int(svc.read(cg/'memory.swap.max'))==0 and resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'limits')
    need(os.environ.get('CUDA_VISIBLE_DEVICES')==svc.GPU and not any(k.startswith('BASALT_') for k in os.environ),'env')
    with (DEST.parent/'device.lock').open('a') as lock,(base/'T368/device.lock').open('rb') as old:
        for f in [lock,old]:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        audit_gate();runs=[one(i,m,o,cg) for i,(m,o) in enumerate(schedule)]
        with (root/'complete.json').open('x') as f:json.dump(dict(runs=runs,plan=pin),f,allow_nan=False)
        print('PASS',task,root.name,sha(root/'complete.json'),flush=True)

def launch(label):
    audit_gate();root.mkdir(mode=0o700,parents=True)
    opts=['RuntimeMaxSec=3600','MemoryMax=82G','MemorySwapMax=0','LimitCORE=0','LimitFSIZE=214604800','UMask=0077','TimeoutStopSec=90','KillMode=control-group','StandardOutput=append:'+str(root/'trace.log'),'StandardError=inherit']
    env=['/usr/bin/env','-i','PATH=/usr/bin:/opt/cuda/bin','LD_LIBRARY_PATH=/opt/cuda/lib64','LANG=C.UTF-8','CUDA_DEVICE_ORDER=PCI_BUS_ID','CUDA_VISIBLE_DEVICES='+svc.GPU,'XDG_RUNTIME_DIR=/run/user/'+str(os.getuid()),'HOME='+str(Path.home()),'TMPDIR='+str(root),'OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1','MKL_NUM_THREADS=1']
    sp.run(['systemd-run','--user','--collect','--wait','--unit='+unit,'--working-directory='+str(root),*('--property='+v for v in opts),*env,'/usr/bin/python3','-IB',str(Path(__file__).resolve()),label,'inside'],check=True)
    need((root/'complete.json').exists(),'missing receipt');print(root,sha(root/'complete.json'),flush=True)
if __name__=='__main__':
    os.umask(0o077);label,action=sys.argv[1:];setup(label)
    if action=='inside':inside()
    elif action=='launch':launch(label)
    elif action=='check':print(label,schedule,pin,A.flags()['argv'])
    else:raise ValueError(action)
