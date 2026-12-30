"""Engine A: dev smoke / stock repeatability / Engram only, one resident server at a time."""
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import resource
import secrets
import shutil
import socket
import subprocess as sp
import sys
import time

LAB=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(LAB/'scripts'),str(LAB/'probes/engine_a')]
import engine_a_treatment as treatment
import ista_budget_guard as g
from ista_budget_guard import match, require as need
import ista_pilot_guard as pilot
import client
import grade
from suite import blob, order, sha

FREEZE='9045a2984b2dae347e5be9b54f7a3ac7dc2c9dafcb2160c1fe1cb44c547a4743'
SCHEDULE={364:('dev',),365:('forward','reverse'),366:('dev',),367:('forward','forward','reverse','reverse')}


def pack_of(task,index):
    return treatment.PATH if treatment.ARMS[task][index]=='B' else g.config.PACK


def argv_for(sub,pack):
    argv=flags()['argv']; argv[2]=str(pack)
    return argv+['--api-key-file',str(sub/'auth')]
ENDPOINT=('127.0.0.1',18942)


def frozen():
    pin=(LAB/'.scratch/T363/freeze.sha256').read_bytes()
    need(sha(pin)==FREEZE,'T363 freeze')
    for row in pin.decode().splitlines():
        digest,name=row.split('  ')
        need(pilot.digest(LAB/name)==digest,'T363 changed')
    return client.suite()


def flags():
    opts=g.config.plan('a1')
    opts['requested_budget_gib']=opts['argv'][-1]='59.50'
    opts['requested_budget_bytes']=int(59.5*2**30)
    return opts


def web(path,key):
    con=http.client.HTTPConnection(*ENDPOINT,timeout=4)
    try:
        con.request('GET',path,headers={'Authorization':'Bearer '+key})
        r=con.getresponse(); raw=r.read(4_000_001)
        need(len(raw)<4_000_001,'response limit')
        if path=='/health':
            v=json.loads(raw)
            need(v.get('service')=='basalt','health identity')
            if r.status==503 and v.get('status')=='starting' and not v.get('loaded'):
                return False
            need(r.status==200 and not v['images'] and v['model']=='basalt','service configuration')
            return bool(v['loaded'])
        need(r.status==200,'metrics')
        return raw.decode()
    finally:
        con.close()


def bound(server,stock,pack):
    tree=[stock.psutil.Process(server.pid),*stock.psutil.Process(server.pid).children(recursive=True)]
    listeners=[(p.pid,t.laddr) for p in tree for t in p.net_connections(kind='tcp') if t.status=='LISTEN']
    need(len(listeners)==1 and tuple(listeners[0][1])==ENDPOINT,'listener ownership')
    gpu=stock.capture('/usr/bin/nvidia-smi','-i',stock.bdf,'--query-compute-apps=pid','--format=csv,noheader,nounits')
    need(gpu.isdecimal() and int(gpu) in [p.pid for p in tree],'engine ownership')
    proc=Path('/proc',gpu)
    need((proc/'exe').samefile(g.config.ENGINE),'loaded engine')
    for fd in (proc/'fd').iterdir():
        try:
            if fd.samefile(pack):
                break
        except FileNotFoundError:
            continue
    else:
        raise RuntimeError('engine pack descriptor')
    return dict(server=server.pid,engine=int(gpu),birth=int((proc/'stat').read_text().rsplit(')',1)[1].split()[19]),listener=listeners[0][0])


def snapshot(server,stock,ids,pack):
    need(bound(server,stock,pack)==ids,'engine restarted')
    ps=[stock.psutil.Process(server.pid),*stock.psutil.Process(server.pid).children(recursive=True)]
    data={str(p.pid):[int(match(r'(?m)^Pss:\s+(\d+) kB$',Path('/proc',str(p.pid),'smaps_rollup').read_text()))*1024,
                       p.io_counters().read_bytes] for p in ps}
    return dict(at=time.monotonic_ns(),pss=sum(t[0] for t in data.values()),reads=data[str(ids['engine'])][1],procs=data)


def placement_history(text):
    # ExpertTier::grow_start reattaches the extension after large prompt workspaces.
    # Check startup independently. Do not infer an extra model load from a later grow.
    history=[]; startup=[]; completed=0
    for line in text.splitlines():
        if 'basalt serve: prompt ' in line:
            completed+=1
        if 'beside the prompt workspaces' in line:
            n,m=map(int,match(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)$',line))
            need(50<=n<=60 and (not history or m==history[0]['primary']),'GPU extension bounds')
            history.append(dict(after=completed,slots=n,primary=m))
            if len(history)>1:
                need(completed>0,'second startup attachment')
                continue
        startup.append(line)
    tier=g.placements('\n'.join(startup),flags())
    need(history and history[0]==dict(after=0,slots=tier['slots'],primary=tier['primary']),'initial attachment')
    return tier,history


def check_logs(sub,records):
    log,=sub.glob('.cache/basalt/*/engine.log')
    text=log.read_text()
    tier,attachments=placement_history(text)
    need(tier['ram']==213,'RAM placement')
    g.budget_metrics((sub/'metrics').read_text(),flags(),tier)
    match('context 8192 tokens .*--kv fp8',text)
    front=(sub/'server.log').read_text()
    match(r'ready +http://127\.0\.0\.1:18942/v1 .*api-key=on',front)
    match('ctx=8192 ple-io=direct kv=fp8 ram-reserve=8192MiB reserve=2304MiB resident-budget=59.50GiB max-running=1',front)
    need(len(re.findall(r'\[server\] s1 done ',front))==len(records),'request count')
    logs=re.findall(r'basalt serve: prompt (\d+) tokens = (\d+) reused \+ (\d+) read .*?, (\d+) generated in ',text)
    need(len(logs)==len(records)==text.count('basalt serve: prompt '),'extra/missing engine request')
    for (a,b,c,n),r in zip(logs,records.values(),strict=True):
        # The native process can count the terminal EOS that was not emitted to the API.
        need(int(a)==int(c)==r['prompt_n'] and int(b)==0 and int(n)-r['tokens'] in ((0,1) if r['stop']=='stop' else (0,)),'native request mismatch')
    reads=int(match(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)',text))
    drops=int(match(r'TIER final: .*?0\.0% second card.*?dropped (\d+),',text))
    return dict(tier=tier,attachments=attachments,expert_reads=reads,drops=drops,engine_log=pilot.digest(log),front_log=pilot.digest(sub/'server.log'),metrics=pilot.digest(sub/'metrics'))


def replay(sub,mode,plan,pack):
    data=json.loads((sub/'run.json').read_bytes())
    need(data['mode']==mode and data['exit']==0 and data['argv']==argv_for(sub,pack) and not (sub/'auth').exists(),'service receipt')
    ids=order(mode); rows={}; answers={}; receipts=[]; requests=set(); responses=set()
    need(len(list(sub.glob('[0-9][0-9][0-9].json')))==len(ids),'case files')
    end=data['start']; snapshots=data['snapshots']
    checkpoints=['ready',('S0' if mode=='dev' else 'S2'),'last']
    need(list(snapshots)==checkpoints,'checkpoint count')
    for i,name in enumerate(ids):
        raw=(sub/f'{i:03}.json').read_bytes(); r=json.loads(raw)
        need(end<r['start_ns'] and r['response_id'] not in responses and r['client_request_id'] not in requests,'overlap/reuse')
        if i==0: need(snapshots['ready']['at']<r['start_ns'],'ready snapshot')
        if i==(1 if mode=='dev' else 3): need(end<snapshots[checkpoints[1]]['at']<r['start_ns'],'speed snapshot')
        requests.add(r['client_request_id']); responses.add(r['response_id']); end=r['observed_end_ns']
        rows[name]=client.validate(plan['rows'][name],r)
        if not name.startswith('S'):
            answers[name]=(r['text'],r['finish_reason'])
        receipts.append(sha(raw))
    need(end<snapshots['last']['at']<data['end'],'final snapshot')
    last=-1
    for snap in snapshots.values():
        need(0<snap['pss']==sum(v[0] for v in snap['procs'].values()) and snap['reads']>=last,'PSS/read accounting')
        last=snap['reads']
    log=check_logs(sub,rows)
    need(log['tier']==data['tier'],'placement drift')
    # Grader sees no configuration or arm label, and runs only on a complete start after server exit.
    scores={k:grade.grade(plan['rows'][k],*a) for k,a in answers.items()}
    return dict(log=log,service=data,raw=receipts,rows=rows,scores=scores)


def verify(folder,task):
    need(folder==LAB/f'.scratch/T{task}/live','wrong cohort')
    if task>=366: treatment.verify()
    plan=frozen(); starts=[]
    for i,mode in enumerate(SCHEDULE[task]):
        starts.append(replay(folder/str(i),mode,plan,pack_of(task,i)))
    need(all(x['service']['end']<y['service']['start'] and x['service']['ids']!=y['service']['ids'] for x,y in zip(starts,starts[1:])),'fresh starts')
    if task in (364,366):
        need(len(starts[0]['scores'])==4,'development scope')
        summary=dict(development_only=True,validated_requests=5,placement=starts[0]['log']['tier'])
    elif task==365:
        summary=grade.stable([s['scores'] for s in starts],[s['rows'] for s in starts])
    else:
        summary=treatment.judge(starts,grade)
    return dict(task=task,suite=client.PIN,summary=summary,starts=starts)


def run(sub,mode,cg,stock,check,plan,pack):
    sub.mkdir(mode=0o700)
    stock.journal(); g.recent(stock); stock.health('pre'); check(); g.sample(cg,'pre')
    need(stock.psutil.virtual_memory().available>=74*2**30,'low host headroom')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); sock.bind(ENDPOINT)
    key=secrets.token_hex(32); auth=sub/'auth'
    with auth.open('x') as f: f.write(key+'\n')
    argv=argv_for(sub,pack)
    env=pilot.env_for(sub); env.update(PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONPYCACHEPREFIX=str(sub/'bytecode'))
    start=time.monotonic_ns(); snapshots={}
    with (sub/'server.log').open('x') as log:
        server=sp.Popen(argv,cwd=sub,env=env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
        def observe():
            need(server.poll() is None,'server exited')
            stock.health('serve',server); g.sample(cg,'serial'); g.recent(stock); check()
        try:
            deadline=time.monotonic()+420
            while time.monotonic()<deadline:
                observe()
                try:
                    if web('/health',key): break
                except (ConnectionRefusedError,TimeoutError): pass
                time.sleep(2)
            else: raise TimeoutError('startup deadline')
            ids=bound(server,stock,pack)
            engine,=sub.glob('.cache/basalt/*/engine.log')
            tier=g.placements(engine.read_text(),flags()); need(tier['ram']==213,'RAM placement')
            metrics=web('/metrics?format=prometheus',key)
            g.budget_metrics(metrics,flags(),tier)
            (sub/'metrics').write_text('\n'.join(x for x in metrics.splitlines() if x.startswith(('basalt_resident_budget_requested_bytes','basalt_ram_experts_bytes')))+'\n')
            print('READY',mode,tier,flush=True); observe(); snapshots['ready']=snapshot(server,stock,ids,pack)
            for i,name in enumerate(order(mode)):
                proc=sp.Popen([str(g.config.PYTHON),'-IB',str(LAB/'probes/engine_a/client.py'),mode,str(i)],env=env,cwd=sub)
                try:
                    deadline=time.monotonic()+315
                    while proc.poll() is None:
                        need(time.monotonic()<deadline,'response deadline'); observe()
                        try: proc.wait(timeout=1.5)
                        except sp.TimeoutExpired: pass
                    need(proc.returncode==0,'failed request '+str(i))
                finally:
                    if proc.poll() is None: proc.terminate(); proc.wait(timeout=6)
                r=json.loads((sub/f'{i:03}.json').read_bytes()); client.validate(plan['rows'][name],r)
                print('RECEIVED',i,flush=True)
                if name==('S0' if mode=='dev' else 'S2'):
                    snapshots[name]=snapshot(server,stock,ids,pack)
            observe(); snapshots['last']=snapshot(server,stock,ids,pack)
        finally:
            if server.poll() is None: server.terminate()
            auth.unlink(missing_ok=True)
            server.wait(timeout=45)
            print('SERVER EXIT',server.returncode,flush=True)
    need(server.returncode==0,'unclean shutdown'); stock.health('post'); stock.journal(); g.recent(stock); check(); g.sample(cg,'post')
    with (sub/'run.json').open('x') as f:
        json.dump(dict(mode=mode,start=start,end=time.monotonic_ns(),exit=server.returncode,argv=argv,ids=ids,tier=tier,snapshots=snapshots),f,allow_nan=False)


def main(task):
    root=LAB/f'.scratch/T{task}'; folder=root/'live'
    need(folder==Path.cwd() and folder.stat().st_mode&0o777==0o700 and folder.stat().st_uid==os.getuid() and not any(folder.iterdir()),'private service')
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    need(cg.name==f'basalt-a{task}.service' and cg.parent.name==f'labserve{task}.slice' and
         int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0,'dedicated cgroup')
    need(os.environ['CUDA_VISIBLE_DEVICES']==g.config.UUID and not any(k.startswith(('BASALT_','LAB')) for k in os.environ),'environment')
    need(resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'core limit')
    owner=int(os.environ['SERIAL_OWNER']); birth=os.environ['SERIAL_BIRTH']
    def check():
        need(not (root/'broken').exists() and Path('/proc',str(owner),'stat').read_text().rsplit(')',1)[1].split()[19]==birth,'lease owner')
        need(shutil.disk_usage(root).free>32*2**30,'disk floor'); g.pack_id()
        locks=[g.config.PACK,g.config.ENGINE,LAB/'.scratch/T042/download.lock',LAB/'.scratch/T050/download.lock']
        if task>=366:
            treatment.identity(); locks.append(treatment.PATH)
        for path in locks:
            with path.open('rb') as f:
                try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: continue
                raise RuntimeError('missing lease lock')
        env=dict(XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',PATH='/usr/bin')
        need(sp.check_output(['/usr/bin/systemctl','--user','is-active','qwen-asr.service'],timeout=5,env=env).strip()==b'active','ASR')
    check(); plan=frozen(); libs=pilot.integrity(); stock=g.bootstrap(flags())
    if task>=366: treatment.verify()
    try:
        for i,mode in enumerate(SCHEDULE[task]):
            run(folder/str(i),mode,cg,stock,check,plan,pack_of(task,i))
    finally:
        g.sample(cg,'final'); stock.health('post'); stock.journal(); g.recent(stock); check()
        need(libs==pilot.integrity(),'runtime change')
    report=verify(folder,task)
    with (folder/'candidate.json').open('x') as f: json.dump(report,f,allow_nan=False)


if __name__=='__main__':
    need(sys.argv[1:] in (['--serve364'],['--serve365'],['--serve366'],['--serve367']),'explicit serving mode')
    main(int(sys.argv[1][-3:]))
