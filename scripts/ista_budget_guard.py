"""C007 T186: one pinned stock RAM-budget arm per isolated user service. No peer."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess as sp
import sys
import time

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB / '.scratch/T186'
CLIENT = LAB / 'probes/ista_budget_live/client.py'
sys.path.insert(0, str(LAB/'scripts'))
import basalt_budget as config


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def match(pattern, text):
    values = re.findall(pattern, text)
    require(len(values) == 1, 'missing or duplicate: ' + pattern)
    return values[0]


def placements(text, flags):
    primary, ram, file = map(int, match(r'expert homes of 384 per layer: main card (30|31), second card 0, RAM (\d+), file (\d+); main card copies 0', text))
    slots = int(match(rf'VRAM expert tier (\d+) of 384 experts per layer \({primary} beside the prompt workspaces\)', text))
    match(rf'VRAM expert tier [\d.]+ GiB, {primary} of 384 experts per layer',text)
    limit = flags['requested_budget_bytes'] // 299151360
    # Less available host room may cap the larger arm. Retain such evidence only as exploratory.
    require((ram == limit or (limit == 222 and 210 <= ram < limit)) and primary+ram+file == 384, 'unexpected host capacity')
    require(50 <= slots <= 60, 'unexpected GPU slot count')
    copies = (slots-primary)*40
    match(rf'VRAM expert tier seed: {copies} of {copies} copy slots filled from the {ram} experts a layer held in RAM', text)
    match(rf'RAM expert tier [\d.]+ GiB \({ram} of 384 experts per layer\) loaded in ', text)
    match('CPU pool 15 workers', text)
    match('drafter on GPU 0: .*?32 of 128 experts per stage, windows of at most 6 tokens', text)
    return dict(primary=primary, ram=ram, file=file, slots=slots, exact_t181=primary == 31 and slots == 55 and ram == limit)


def budget_metrics(data, flags, tier):
    for key, expected in [('resident_budget_requested_bytes', flags['requested_budget_bytes']),
                          ('ram_experts_bytes', ((tier['ram']+1)*299151360 >> 20) << 20)]:
        val = match(r'(?m)^basalt_' + key + r'\{[^\n]+?\}\s+([\d.eE+\-]+)$', data)
        require(float(val) == expected, 'engine did not apply ' + key)


def web(path):
    con = http.client.HTTPConnection('127.0.0.1', 18942, timeout=4)
    try:
        con.request('GET', path)
        r = con.getresponse()
        body = r.read(4_000_001)
        require(len(body) <= 4_000_000, 'oversize server response')
        if r.status == 503 and path == '/health':
            data=json.loads(body)
            require(data.get('service')=='basalt' and data.get('status')=='starting' and not data.get('loaded'), 'unexpected health 503')
        else:
            require(r.status == 200, 'server ' + path)
        return body.decode()
    finally:
        con.close()


def pack_id():
    s = config.PACK.lstat()
    require(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1 and s.st_uid==os.getuid(), 'pack ownership')
    require((s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns)==(48,10408795,241049124689,1798183820622622570,1798183716739682630), 'pack changed')


def bootstrap(flags):
    for path, sha in [('scripts/basalt_warm.py','3772f9ac537cd18ad7df6bdef34646a319be3a387f4b4dc9b2a51558111018bf'),
                      ('scripts/basalt_budget.py','0dc3565acc4df89229e60c0e90fe6dde61a8282642079c62d5d845914a4e6512'),
                      ('probes/basalt_client/bench.py','cda348666a9e1637aefbdaa57ee85d19500ce6b8c3fc8756834d99c00b075b91'),
                      ('probes/basalt_client/long_code.py','00982ef1b79001125caaeaed5e83c7abe8c27c2edc8123d7e7dcf8fbbc44f060'),
                      (CLIENT, 'da145ef126b7f5faa627a5d72fc0cbbfb465cd7636ec1186f935306c794878db')]:
        require(hashlib.sha256((LAB/path).read_bytes()).hexdigest()==sha, 'unexpected source '+str(path))
    pack_id()
    receipt=(LAB/'.scratch/T189/receipt.json').read_bytes()
    require(hashlib.sha256(receipt).hexdigest()=='47aaa9dddc33c6a6390222a638d590ed71212264dce28b8f6085016704a7ac71', 'T189 full rehash receipt missing or changed')
    require('SHA256 PASS '+flags['pack_sha256_receipt'] in (config.PACK.parent/'download.log').read_text(), 'no T050 receipt')
    with config.PACK.open('rb') as f:
        for name, start, sha in [('header',0,'07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a'),
                                 ('meta',241044553728,'8a03640ef3154ea528e4b1989cc65c656bdb412124b511b5bd2a4d7108664dbf'),
                                 ('experts.layout',115334971392,'3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b')]:
            sample=(LAB/'.scratch/T049'/name).read_bytes()
            f.seek(start)
            require(hashlib.sha256(sample).hexdigest()==sha and f.read(len(sample))==sample, 'T049 '+name)
    require(Path('/proc/sys/kernel/random/boot_id').read_text().strip()=='da683e86-79ba-4b3e-8042-77ab483460b4', 'boot changed')
    # Import only the previous stock preflight and telemetry functions. No T050 execution.
    saved = sys.argv
    try:
        sys.argv=['basalt_warm.py','--check','ista1']
        import basalt_warm as stock
    finally:
        sys.argv=saved
    require(stock.args == flags['argv'][:-2] and stock.uid == config.UUID, 'unexpected stock settings')
    stock.args = flags['argv']
    stock.check()
    return stock


def recent(stock):
    text=stock.capture('/usr/bin/journalctl','-b','-k','--no-pager','--since','2026-12-25 18:48:01','-o','cat')
    require(text and 'No entries' not in text and not re.search(r'NVRM:|Xid |AER:|PCIe Bus Error|WARNING:|nvidia-drm|PM: suspend entry|oom-kill:|Out of memory:',text,re.I), 'new driver/platform event')


def counters(file):
    return {name:int(n) for name,n in (line.split() for line in file.read_text().splitlines())}


def sample(cg, phase, server=None, detail=False):
    memory=counters(cg/'memory.stat')
    events=counters(cg/'memory.events')
    swap=int((cg/'memory.swap.current').read_text())
    require(not swap and not any(events[k] for k in ('oom','oom_kill','max')), 'cgroup pressure')
    pss=0
    if server and detail:
        for pid in (cg/'cgroup.procs').read_text().splitlines():
            try:
                pss+=int(match(r'(?m)^Pss:\s+(\d+) kB$', Path('/proc',pid,'smaps_rollup').read_text()))*1024
            except (FileNotFoundError,ProcessLookupError):
                continue
    print(json.dumps(dict(sample=phase, time_ns=time.monotonic_ns(), memory={k:memory[k] for k in ('anon','file','shmem','kernel')},
                          current=int((cg/'memory.current').read_text()),peak=int((cg/'memory.peak').read_text()),
                          events=events,swap=swap,pss=pss,
                          # User slice may delegate memory+pids only. stock.health reports per-PID read_bytes.
                          io=(cg/'io.stat').read_text().splitlines() if (cg/'io.stat').is_file() else None,
                          vm={k:v for k,v in counters(Path('/proc/vmstat')).items() if k in ('pswpin','pswpout')})),flush=True)


def result(folder, phase, expected):
    records=[json.loads(line) for line in (folder/(phase+'.jsonl')).read_text().splitlines()]
    row,=[r for r in records if r['kind']=='stream']
    t=row['server_timings']
    digest,size=(folder/(phase+'.sha256')).read_text().split()
    require(re.fullmatch('[0-9a-f]{64}',digest) and int(size)>0 and row['ok'] and row['finish_reason']=='length', 'invalid completion')
    require(row['usage']['completion_tokens']==t['predicted_n']==expected and t['cache_n']==0 and t['prompt_n']==(114 if phase=='first' else 112), 'unexpected workload')
    require(0<t['draft_n_accepted']<=t['draft_n'] and t['decode_window_tokens']==expected and t['decode_windows']>0, 'draft control')
    require(row['request']['temperature']==0 and not row['request']['chat_template_kwargs']['enable_thinking'] and not row['usage']['completion_tokens_details']['reasoning_tokens'], 'sampling control')
    return dict(sha256=digest,nbytes=int(size),ttft=row['ttft_s'],e2e=row['e2e_s'],timings=t)


def execute(label):
    flags=config.plan(label)
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
    require(cg.name=='basalt-budget-'+label+'.service' and int((cg/'memory.max').read_text())==82*2**30 and int((cg/'memory.swap.max').read_text())==0, 'dedicated service required')
    folder=ROOT/label
    require(folder.resolve()==folder and folder.stat().st_mode&0o777==0o700 and folder.stat().st_uid==os.getuid(), 'private directory')
    require(Path(os.environ['HOME'])==folder and Path(os.environ['TMPDIR'])==folder and not any(folder.iterdir()), 'stale home')
    require(os.environ['CUDA_VISIBLE_DEVICES']==config.UUID and not any(k.startswith('BASALT_') for k in os.environ),'unexpected environment')
    stock=bootstrap(flags)
    stock.journal(); recent(stock); stock.health('pre'); sample(cg,'pre')
    require(stock.psutil.virtual_memory().available>=74*2**30,'low host headroom')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('127.0.0.1',18942))
    env=dict(os.environ,XDG_CACHE_HOME=str(folder/'cache'),XDG_CONFIG_HOME=str(folder/'config'),XDG_DATA_HOME=str(folder/'data'),CUDA_CACHE_PATH=str(folder/'cuda'))
    outputs={}
    def observe(phase, detail=False):
        require(server.poll() is None,'server exited')
        stock.health(phase,server); sample(cg,phase,server,detail); recent(stock); pack_id()
    with (folder/'server.log').open('x') as log:
        server=sp.Popen(flags['argv'],cwd=folder,env=env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
        try:
            deadline=time.monotonic()+420
            while time.monotonic()<deadline:
                observe('load')
                try:
                    data=json.loads(web('/health'))
                    if data.get('loaded'):
                        require(data['service']=='basalt' and not data['images'] and data['model']=='basalt','wrong service')
                        break
                except (ConnectionRefusedError,TimeoutError):
                    pass
                time.sleep(2)
            else:
                raise TimeoutError('startup deadline')
            engine_log,=folder.glob('.cache/basalt/*/engine.log')
            tier=placements(engine_log.read_text(),flags)
            print('TIER',tier,flush=True)
            metrics=web('/metrics?format=prometheus')
            (folder/'budget-metrics.txt').write_text('\n'.join(x for x in metrics.splitlines() if x.startswith(('basalt_resident_budget_requested_bytes','basalt_ram_experts_bytes')))+'\n')
            budget_metrics(metrics,flags,tier)
            observe('ready',True)
            for phase,count in [('first',512),('second',2048)]:
                client=sp.Popen([str(config.PYTHON),'-IB',str(CLIENT),phase],env=env,cwd=folder)
                try:
                    deadline=time.monotonic()+420
                    while client.poll() is None:
                        require(time.monotonic()<deadline,'request deadline')
                        observe(phase)
                        try: client.wait(timeout=1.5)
                        except sp.TimeoutExpired: pass
                    require(client.returncode==0,'client validation failed')
                finally:
                    if client.poll() is None:
                        client.terminate(); client.wait(timeout=8)
                observe('after-'+phase,True)
                outputs[phase]=result(folder,phase,count)
                print('RESULT',phase,outputs[phase],flush=True)
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=45)
            print('server exit',server.returncode,flush=True)
    stock.health('post'); stock.journal(); recent(stock); pack_id(); sample(cg,'post')
    require(server.returncode==0,'unclean server close')
    text=engine_log.read_text()
    require(placements(text,flags)==tier and len(re.findall('basalt serve: prompt ',text))==2, 'unexpected external session or drift')
    reads=int(match(r'TIER final: (\d+) experts read into the RAM tier \(unbuffered\)',text))
    match(r'TIER final: .*?0\.0% second card.*?dropped 0,',text)
    with (folder/'complete.json').open('x') as f:
        json.dump(dict(label=label, tier=tier, requests=outputs, read_blobs=reads),f,allow_nan=False,indent=2)
    print('validated clean arm',label,flush=True)


if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1]=='--stock-solo' and sys.argv[2] in config.BUDGETS,'explicit arm required')
    execute(sys.argv[2])
