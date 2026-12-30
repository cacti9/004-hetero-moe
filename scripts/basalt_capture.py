"""T097 desktop-active 5090 synthetic fidelity capture. Dedicated user service only."""
import hashlib, http.client, json, os, re, signal, subprocess as sp, sys, time
from pathlib import Path
import psutil

lab=Path(__file__).resolve().parents[1]
base=lab/'.scratch/T042'
stock=lab/'.scratch/T090/stage'
exe=stock/'bin/basalt'
arm=sys.argv[2]
if arm not in ('off','on','health'):raise ValueError('bad arm')
pack=lab/'.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
run=lab/'.scratch/T097'/arm
uid='GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
bdf='0000:01:00.0'
port=18942
python=base/'venv/bin/python'
args=[str(exe),'serve',str(pack),'--python',str(python),'--host','127.0.0.1','--port',str(port),
      '--alias','basalt','--gpu','0','--vision','off','--max-running','1','--max-context','8192',
      '--ple-io','direct','--kv','fp8','--ram-reserve-mib','8192','--vram-reserve-mib','2304']

def recent():
    text=capture('/usr/bin/journalctl','-b','-k','--no-pager','--since','2026-12-25 18:48:01','-o','cat')
    need(text and 'No entries' not in text and not re.search(r'NVRM:|Xid |AER:|PCIe Bus Error|WARNING:|nvidia-drm|PM: suspend entry',text,re.I),'new driver or platform fault')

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
    recent()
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
    need(hashlib.sha256(exe.read_bytes()).hexdigest()=='1a169aeef9c6d0b0a6e8b71241034dd4cd3aeee1a0914bef4a0901555352c9ad','engine hash')
    sys.path.insert(0,str(stock))
    from serve import config
    ap=config.build_parser()
    known=config.engine_flags_of(str(exe))
    need(known,'no engine flag table')
    _,extras=ap.parse_known_args(args[5:])
    config.check_engine_flags(extras,known,'control')
    print('flags OK',args,flush=True)

def measure():
    expected='8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae'
    need(pack.is_file() and not pack.is_symlink() and pack.stat().st_size==241049124689,'pack missing')
    need('SHA256 PASS '+expected in (pack.parent/'download.log').read_text(),'no verified download')
    if arm != 'health':
        with pack.open('rb') as f:
            for section,offset in [('header',0),('meta',241044553728),('experts.layout',115334971392)]:
                reference=(lab/'.scratch/T049'/section).read_bytes()
                f.seek(offset);need(f.read(len(reference))==reference,'T049 metadata mismatch')
    need(Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')=='da683e8679ba4b3e804277ab483460b4','boot changed')
    check(); journal(); health('pre')
    run.mkdir(mode=0o700)
    env=dict(os.environ,HOME=str(run),XDG_CACHE_HOME=str(run/'cache'),XDG_CONFIG_HOME=str(run/'config'),
             XDG_DATA_HOME=str(run/'data'),TMPDIR=str(run),CUDA_VISIBLE_DEVICES=uid,CUDA_DEVICE_ORDER='PCI_BUS_ID',
             LONG_CONTEXT='1' if arm.endswith('-long') else '0',CUDA_CACHE_PATH=str(run/'cuda'),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1')
    env.pop('BASALT_ISTA_TRACE_DIR',None)
    env.pop('BASALT_ISTA_CAPTURE_DIR',None)
    if arm=='health':
        sys.path.insert(0,str(lab/'probes/cuda_health'))
        os.environ['CUDA_VISIBLE_DEVICES']=uid
        os.environ['CUDA_DEVICE_ORDER']='PCI_BUS_ID'
        import worker
        result=worker.transfer(worker.Driver())
        print(json.dumps(result),flush=True)
        health('post');journal()
        (run/'passed').write_text(uid)
        return
    need((run.parent/'health/passed').read_text()==uid,'no diagnostic')
    server_env=env.copy()
    if arm=='on':
        need((run.parent/'off/passed').is_file(),'no matched control')
        (run/'capture').mkdir(mode=0o700)
        server_env['BASALT_ISTA_CAPTURE_DIR']=str(run/'capture')
    with (run/'server.log').open('x') as log:
        server=sp.Popen(args,cwd=run,env=server_env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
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
            if arm=='on': need(not list((run/'capture').iterdir()),'unexpected startup output')
            for phase in ('first',):
                env['WARM_PHASE']=phase
                cmd=[str(python),'-IB',str(lab/'probes/basalt_client/long_code.py'),'--endpoint',f'http://127.0.0.1:{port}',
                     '--concurrency','1','--rounds','1','--max-tokens','128','--timeout','180','--idle-timeout','120',
                     '--run-id','t097-'+arm+'-'+phase,'--output',str(run/(phase+'.jsonl'))]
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
                stream,=[r for r in rows if r['kind']=='stream']
                t=stream['server_timings']
                need(stream['ok'] and stream['usage']['completion_tokens']>0 and not stream['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0),'unexpected response or reasoning')
                need(t['decode_windows']>=12 and t['cache_n']==0 and t['predicted_n']==128,'unexpected request scope')
                print('RESULT',phase,t['prompt_n'],t['predicted_n'],t['decode_windows'],flush=True)
        finally:
            if server.poll() is None:
                server.terminate()  # parent sends QUIT, allowing engine capture flush
                server.wait(timeout=45)
            print('server exit',server.returncode,flush=True)
    health('post');journal(); need(server.returncode==0,'unclean server exit')
    (run/'passed').write_text(uid)
    print('control collection completed',flush=True)

if __name__=='__main__':
    if sys.argv[1]=='--check':check();journal();health('pre')
    elif sys.argv[1]=='--desktop-active-control':measure()
    else:raise SystemExit('expected --check or --desktop-active-control')
