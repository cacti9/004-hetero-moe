"""T378: ABBA single-resident matched comparison; one run directory, no intermediate scoring."""
import sys,os,time,subprocess as sp,socket,secrets,re,json,importlib.util
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
spec=importlib.util.spec_from_file_location('bhservice',here/'serve.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
# Do not let local serve.py shadow the pinned Basalt frontend.
import workload as w
from engine_a_guard import g,need,pilot,client
A=b.a
root=w.folder/'live'

def one(i,arm,mode,plan,cg,stock,check):
    sub=root/str(i); sub.mkdir(mode=0o700)
    stock.journal();g.recent(stock);stock.health('pre');check();g.sample(cg,'pre');b.hw.check()
    need(stock.psutil.virtual_memory().available>=74*2**30,'headroom')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);sock.bind(A.ENDPOINT)
    key=secrets.token_hex(32); auth=sub/'auth'
    with auth.open('x') as f:f.write(key+'\n')
    pack=g.config.PACK;argv=A.argv_for(sub,pack)
    env=pilot.env_for(sub);env.update(PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONPYCACHEPREFIX=str(sub/'bytecode'))
    if arm=='B':env.update(BASALT_BH_BANK=str(b.bank))
    start=time.monotonic_ns(); snaps={}; rows={}; raw=[]; names=plan['plans'][mode]
    with (sub/'server.log').open('x') as log:
        server=sp.Popen(argv,cwd=sub,env=env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
        def observe():
            need(server.poll() is None,'server exited');stock.health('serve',server);g.sample(cg,'serial');g.recent(stock);check()
        try:
            deadline=time.monotonic()+420
            while time.monotonic()<deadline:
                observe()
                try:
                    if A.web('/health',key):break
                except (ConnectionRefusedError,TimeoutError):pass
                time.sleep(2)
            else:raise TimeoutError('startup')
            ids=A.bound(server,stock,pack)
            engine,=sub.glob('.cache/basalt/*/engine.log')
            tier=g.placements(engine.read_text(),A.flags());need(tier['ram']==213,'RAM')
            metrics=A.web('/metrics?format=prometheus',key);g.budget_metrics(metrics,A.flags(),tier)
            (sub/'metrics').write_text('\n'.join(x for x in metrics.splitlines() if x.startswith(('basalt_resident_budget_requested_bytes','basalt_ram_experts_bytes')))+'\n')
            print('READY',i,tier,flush=True); observe();snaps['ready']=A.snapshot(server,stock,ids,pack)
            last=snaps['ready']['at']
            for j,name in enumerate(names):
                proc=sp.Popen([str(g.config.PYTHON),'-IB',str(here/'workload.py'),mode,str(j)],env=env,cwd=sub)
                try:
                    deadline=time.monotonic()+315
                    while proc.poll() is None:
                        need(time.monotonic()<deadline,'response deadline');observe()
                        try:proc.wait(timeout=1.5)
                        except sp.TimeoutExpired:pass
                    need(proc.returncode==0,'failed request '+name)
                finally:
                    if proc.poll() is None:proc.terminate();proc.wait(timeout=6)
                data=(sub/f'{j:03}.json').read_bytes();r=json.loads(data);raw.append(w.sha(data))
                rows[name]=client.validate(plan['rows'][name],r)
                need(last<r['start_ns'],'request order');last=r['observed_end_ns']
                if name[0] in 'SL':snaps[name]=A.snapshot(server,stock,ids,pack)
                print('RECEIVED',i,j,flush=True)
            observe();snaps['last']=A.snapshot(server,stock,ids,pack)
        finally:
            if server.poll() is None:server.terminate()
            auth.unlink(missing_ok=True);server.wait(timeout=45);print('SERVER EXIT',i,server.returncode,flush=True)
    need(server.returncode==0,'shutdown');time.sleep(1);stock.health('post');stock.journal();g.recent(stock);check();g.sample(cg,'post');b.hw.check()
    stats=A.check_logs(sub,rows);need(stats['tier']==tier and stats['drops']==0,'tier policy')
    text=engine.read_text();peer=re.findall(r'BH card=0 prefill=(\d) calls=(\d+) pairs=(\d+) worker_us=(\d+) join_us=(\d+)',text)
    if arm=='B':
        need(text.count('GRID id=')==1 and 'GRID id=0' in text and text.count('BH parked all opened cards')==1 and 'BH loaded width=75 bytes=29859840000' in text and 'BH shutdown failure' not in text and 'BH EXACT' not in text,'peer lifecycle')
        need([x[0] for x in peer]==['0','1'] and all(int(x[2])>=int(x[1])>0 for x in peer),'peer dispatch')
    else:need(not peer and 'GRID id=' not in text,'unexpected peer')
    record=dict(arm=arm,mode=mode,argv=argv,ids=ids,start=start,end=time.monotonic_ns(),rows=rows,hashes=raw,stats=stats,snapshots=snaps,peer=peer,exe=pilot.digest(g.config.ENGINE))
    with (sub/'run.json').open('x') as f: json.dump(record,f,allow_nan=False)
    return record

def compare(cg,stock,check):
    plan=w.load(); vanilla=g.config.ENGINE; runs=[]
    try:
        for i,arm in enumerate('ABBA'):
            g.config.ENGINE=vanilla if arm=='A' else b.exe
            runs.append(one(i,arm,'forward' if i<2 else 'reverse',plan,cg,stock,check))
    finally:g.config.ENGINE=vanilla
    return dict(runs=runs,plan=w.PIN)

if __name__=='__main__':
    if sys.argv[1:]==['--inside']:
        need(Path.cwd()==root and not (root/'complete.json').exists(),'working directory')
        result=b.run(compare)
        with (root/'complete.json').open('x') as f:json.dump(result,f,allow_nan=False)
        print('PASS T378',flush=True)
    elif sys.argv[1:]==['--pair']:
        need(b.pilot.digest(b.lab/'.scratch/T377/audit-1798252494027879888/complete.json')=='62058af8fa8691937f41d2e94bd8c4f29076b16bf744ede53b858bd773d55254','merge gate')
        w.load();b.launch(True)
    else:raise ValueError('--pair')
