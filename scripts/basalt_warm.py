"""T046 desktop-active stock text control. Run under a dedicated user service cgroup."""
import hashlib, http.client, json, os, re, signal, subprocess as sp, sys, time
from pathlib import Path
import psutil

lab=Path(__file__).resolve().parents[1]
base=lab/'.scratch/T042'
stock=lab/'.scratch/T041'
exe=stock/'bin/basalt'
pack=base/'DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt'
arm=sys.argv[2]
if not re.fullmatch(r'(warm|ista|batch|solo|peer)[0-9]+',arm):raise ValueError('bad arm')
batch=arm.startswith('batch')
paired=arm.startswith(('solo','peer'))
peer=arm.startswith('peer')
if paired:
    stock=lab/'.scratch/T053'
    exe=stock/'bin/basalt'
ista=paired or batch or arm.startswith('ista')
if ista:pack=lab/'.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
run=lab/('.scratch/T055' if paired else '.scratch/T051' if batch else '.scratch/T050' if ista else '.scratch/T046')/arm
uid='GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
bdf='0000:01:00.0'
port=18942
python=base/'venv/bin/python'
args=[str(exe),'serve',str(pack),'--python',str(python),'--host','127.0.0.1','--port',str(port),
      '--alias','basalt','--gpu','0','--vision','off','--max-running','8' if batch else '1','--max-context','8192',
      '--ple-io','direct','--kv','fp8','--ram-reserve-mib','8192','--vram-reserve-mib','2304']

ada='GPU-08767bf4-5e34-17c7-03ec-0b53b77e4248'
if peer:
    args[args.index('--gpu')+1]='0,1'
    args.extend(['--gpu-mode','peer','--peer-reserve-mib','600'])

def need(ok,why):
    if not ok: raise RuntimeError(why)

def capture(*cmd):
    return sp.check_output(cmd,timeout=12,text=True).strip()

def health(phase,server=None):
    q=['/usr/bin/nvidia-smi','-i',bdf,'--format=csv,noheader,nounits']
    ident=capture(*q,'--query-gpu=index,uuid,memory.free,temperature.gpu,utilization.gpu,power.draw').split(', ')
    need(ident[:2]==['0',uid], 'GPU mapping changed')
    apps=capture(*q,'--query-compute-apps=pid')
    procs=[] if server is None else [psutil.Process(server.pid),*psutil.Process(server.pid).children(recursive=True)]
    need(all(int(pid) in {p.pid for p in procs} for pid in apps.splitlines()),'other GPU compute process')
    mem=psutil.virtual_memory().available//2**20
    aer=[]
    for name in ('correctable','nonfatal','fatal'):
        path=Path('/sys/bus/pci/devices')/bdf/('aer_dev_'+name)
        total=[int(s.split()[-1]) for s in path.read_text().splitlines() if s.startswith('TOTAL')]
        need(total==[0],str(path)); aer+=total
    if paired:
        q[2]='0000:10:00.0'
        card=capture(*q,'--query-gpu=index,uuid,memory.free,temperature.gpu,utilization.gpu,power.draw').split(', ')
        pids=capture(*q,'--query-compute-apps=pid').splitlines()
        need(card[:2]==['1',ada] and all(peer and int(pid) in {p.pid for p in procs} for pid in pids),'Ada mapping or competing process')
        need(int(card[2])>(7000 if phase=='pre' else 300) and float(card[3])<85,'Ada resource floor')
        for kind in ('correctable','nonfatal','fatal'):
            f=Path('/sys/bus/pci/devices/0000:10:00.0/aer_dev_'+kind)
            need([int(s.split()[-1]) for s in f.read_text().splitlines() if s.startswith('TOTAL')]==[0],str(f))
        print('ADA',phase,card,pids,flush=True)
    stats=[]
    for p in procs:
        try: stats.append([p.pid,p.name(),p.memory_info().rss,p.io_counters().read_bytes])
        except psutil.NoSuchProcess: pass
    generated=None
    if phase in ('first','second'):
        con=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            con.request('GET','/status'); status=json.loads(con.getresponse().read())
            generated=status.get('generated') if status.get('busy') else None
        finally: con.close()
    print(json.dumps(dict(time=time.time(),monotonic=time.monotonic(),generated=generated,phase=phase,gpu=ident,compute=apps,available_mib=mem,endpoint_aer=aer,processes=stats)),flush=True)
    need(mem>4096 and float(ident[3])<85 and int(ident[2])>1024,'resource safety floor')
    if phase=='pre':need(mem>=60000 and int(ident[2])>=24576,'insufficient headroom')

def journal():
    text=capture('/usr/bin/journalctl','-b','-k','--no-pager','--since','2026-12-25 11:08:00','-o','cat')
    need(text and 'No entries' not in text and not re.search(r'NVRM:|Xid \(|(?:01:00\.0|00:01\.1|10:00\.0|0a:08\.0).*?(?:AER:|PCIe Bus Error)|PM: suspend entry',text,re.I),'check recent GPU, PCIe or suspend events')

def check():
    need(hashlib.sha256(exe.read_bytes()).hexdigest()==('3c2101c3f0e70d23727d71b8d1dfdc5b881090112bf0e8e3c2d3eed4738e8801' if paired else '303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422'),'engine hash')
    sys.path.insert(0,str(stock))
    from serve import config
    ap=config.build_parser()
    known=config.engine_flags_of(str(exe))
    need(known,'no engine flag table')
    _,extras=ap.parse_known_args(args[5:])
    config.check_engine_flags(extras,known,'control')
    print('flags OK',args,flush=True)

def measure():
    expected='8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae' if ista else '62ba6501ffaea903b00b5cd0ff85d67a793856a969cc2423c51b8d9518f57e75'
    need(pack.is_file() and not pack.is_symlink() and pack.stat().st_size==(241049124689 if ista else 300093740257),'pack missing')
    need('SHA256 PASS '+expected in (pack.parent/'download.log').read_text(),'no verified download')
    if ista:
        with pack.open('rb') as f:
            for section,offset in [('header',0),('meta',241044553728),('experts.layout',115334971392)]:
                reference=(lab/'.scratch/T049'/section).read_bytes()
                f.seek(offset);need(f.read(len(reference))==reference,'T049 metadata mismatch')
    need(Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')=='da683e8679ba4b3e804277ab483460b4','boot changed')
    check(); journal(); health('pre')
    run.mkdir(mode=0o700)
    env=dict(os.environ,HOME=str(run),XDG_CACHE_HOME=str(run/'cache'),XDG_CONFIG_HOME=str(run/'config'),
             XDG_DATA_HOME=str(run/'data'),TMPDIR=str(run),CUDA_VISIBLE_DEVICES=uid+(','+ada if peer else ''),CUDA_DEVICE_ORDER='PCI_BUS_ID',
             LONG_CONTEXT='1' if arm.endswith('-long') else '0',CUDA_CACHE_PATH=str(run/'cuda'),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1')
    with (run/'server.log').open('x') as log:
        server=sp.Popen(args,cwd=run,env=env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
        try:
            end=time.monotonic()+900
            while time.monotonic()<end:
                need(server.poll() is None,'server exited')
                health('load',server)
                con=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
                try:
                    con.request('GET','/health'); response=con.getresponse(); data=json.loads(response.read())
                    if response.status==200 and data.get('loaded'):
                        need(data['service']=='basalt' and not data['images'] and data['model']=='basalt','wrong service')
                        print(data,flush=True);break
                except (ConnectionRefusedError,TimeoutError):pass
                finally:con.close()
                time.sleep(3)
            else:raise TimeoutError('model load timeout')
            journal()
            for phase in (('sweep',) if batch else ('first','second')):
                env['WARM_PHASE']=phase
                cmd=[str(python),'-IB',str(lab/'probes/basalt_client/warm_code.py'),'--endpoint',f'http://127.0.0.1:{port}',
                     '--concurrency','1','--rounds','1','--max-tokens','5120','--allow-short','--timeout','600','--idle-timeout','120',
                     '--run-id','t046-'+arm+'-'+phase,'--output',str(run/(phase+'.jsonl'))]
                if batch:
                    cmd=[str(python),'-IB',str(lab/'probes/basalt_client/concurrent_code.py'),'--endpoint',f'http://127.0.0.1:{port}',
                         '--concurrency','1','2','4','8','--rounds','2','--max-tokens','512','--timeout','600','--idle-timeout','180',
                         '--run-id','t051-'+arm,'--output',str(run/'sweep.jsonl')]
                with sp.Popen(cmd,env=env,cwd=run) as client:
                    try:
                        while client.poll() is None:
                            need(server.poll() is None,'server died');health(phase,server)
                            try:client.wait(timeout=1)
                            except sp.TimeoutExpired:pass
                        need(client.returncode==0,'failed client validation')
                    finally:
                        if client.poll() is None:client.terminate()
                journal()
                rows=[json.loads(line) for line in (run/(phase+'.jsonl')).read_text().splitlines()]
                if batch:
                    streams=[r for r in rows if r['kind']=='stream']
                    need(len(streams)==30 and all(r['ok'] and r['usage']['completion_tokens']==512 and not r['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0) and 'first_reasoning_content_ns' not in r for r in streams),'unexpected sweep response')
                    for r in rows:
                        if r['kind']=='summary': print('RESULT',r,flush=True)
                    continue
                stream,=[r for r in rows if r['kind']=='stream']
                t=stream['server_timings']
                need(stream['ok'] and stream['usage']['completion_tokens']>0 and not stream['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0),'unexpected response or reasoning')
                print('RESULT',phase,t,stream['ttft_s'],stream['e2e_s'],flush=True)
        finally:
            if server.poll() is None:
                os.killpg(server.pid,signal.SIGTERM)
                server.wait(timeout=45)
            print('server exit',server.returncode,flush=True)
    health('post');journal(); print('control collection completed',flush=True)

if __name__=='__main__':
    if sys.argv[1]=='--check':check();journal();health('pre')
    elif sys.argv[1]=='--desktop-active-control':measure()
    else:raise SystemExit('expected --check or --desktop-active-control')
