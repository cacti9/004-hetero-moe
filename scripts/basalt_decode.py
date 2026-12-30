"""T044 desktop-active stock text control. Run under a dedicated user service cgroup."""
import hashlib, http.client, json, os, re, signal, subprocess as sp, sys, time
from pathlib import Path
import psutil

lab=Path(__file__).resolve().parents[1]
base=lab/'.scratch/T042'
stock=lab/'.scratch/T041'
exe=stock/'bin/basalt'
pack=base/'DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt'
arm=sys.argv[2]
opts={'plain':['--spec','0'],'spec3':['--spec','3'],'default':[]}
variant=arm.split('-')[0]
if arm not in opts:
    need_parts=arm.split('-')
    if len(need_parts) not in (2,3) or need_parts[1] not in ('8','15') or (len(need_parts)==3 and need_parts[2]!='long'):raise ValueError('bad arm')
    opts[arm]=opts[variant]+['--pool-workers',need_parts[1]]
run=lab/'.scratch/T044'/arm
uid='GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
bdf='0000:01:00.0'
port=18942
python=base/'venv/bin/python'
args=[str(exe),'serve',str(pack),'--python',str(python),'--host','127.0.0.1','--port',str(port),
      '--alias','basalt','--gpu','0','--vision','off','--max-running','1','--max-context','8192',
      *opts[arm],'--suffix-draft','0','--ple-io','direct','--kv','fp8','--ram-reserve-mib','12288',
      '--vram-reserve-mib','4096']

if arm!=variant:
    args[args.index('12288')]='6144'
    args[args.index('4096')]='2304'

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
    stats=[]
    for p in procs:
        try: stats.append([p.pid,p.name(),p.memory_info().rss,p.io_counters().read_bytes])
        except psutil.NoSuchProcess: pass
    print(json.dumps(dict(time=time.time(),phase=phase,gpu=ident,compute=apps,available_mib=mem,endpoint_aer=aer,processes=stats)),flush=True)
    need(mem>4096 and float(ident[3])<85 and int(ident[2])>1024,'resource safety floor')
    if phase=='pre':need(mem>=60000 and int(ident[2])>=24576,'insufficient headroom')

def journal():
    text=capture('/usr/bin/journalctl','-b','-k','--no-pager','--since','2026-12-25 11:08:00','-o','cat')
    need(text and 'No entries' not in text and not re.search(r'NVRM:|Xid \(|(?:01:00\.0|00:01\.1).*?(?:AER:|PCIe Bus Error)|PM: suspend entry',text,re.I),'check recent GPU, PCIe or suspend events')

def check():
    need(hashlib.sha256(exe.read_bytes()).hexdigest()=='303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422','engine hash')
    sys.path.insert(0,str(stock))
    from serve import config
    ap=config.build_parser()
    known=config.engine_flags_of(str(exe))
    need(known,'no engine flag table')
    _,extras=ap.parse_known_args(args[5:])
    config.check_engine_flags(extras,known,'control')
    print('flags OK',args,flush=True)

def measure():
    need(pack.is_file() and not pack.is_symlink() and pack.stat().st_size==300093740257,'pack missing')
    need('SHA256 PASS 62ba6501ffaea903b00b5cd0ff85d67a793856a969cc2423c51b8d9518f57e75' in (base/'download.log').read_text(),'no verified download')
    need(Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')=='da683e8679ba4b3e804277ab483460b4','boot changed')
    check(); journal(); health('pre')
    run.mkdir(mode=0o700)
    env=dict(os.environ,HOME=str(run),XDG_CACHE_HOME=str(run/'cache'),XDG_CONFIG_HOME=str(run/'config'),
             XDG_DATA_HOME=str(run/'data'),TMPDIR=str(run),CUDA_VISIBLE_DEVICES=uid,CUDA_DEVICE_ORDER='PCI_BUS_ID',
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
            for phase,widths,rounds,tokens in [('decode',['1'],1,800)]:
                cmd=[str(python),'-IB',str(lab/'probes/basalt_client/long_code.py'),'--endpoint',f'http://127.0.0.1:{port}',
                     '--concurrency',*widths,'--rounds',str(rounds),'--max-tokens',str(tokens),'--timeout','360','--idle-timeout','120',
                     '--run-id','t044-'+arm,'--output',str(run/(phase+'.jsonl'))]
                with sp.Popen(cmd,env=env,cwd=run) as client:
                    try:
                        while client.poll() is None:
                            need(server.poll() is None,'server died');health(phase,server)
                            try:client.wait(timeout=5)
                            except sp.TimeoutExpired:pass
                        need(client.returncode==0,'failed client validation')
                    finally:
                        if client.poll() is None:client.terminate()
                journal()
                rows=[json.loads(line) for line in (run/'decode.jsonl').read_text().splitlines()]
                stream,=[r for r in rows if r['kind']=='stream']
                t=stream['server_timings']
                need(stream['ok'] and stream['usage']['completion_tokens']==800 and not stream['usage'].get('completion_tokens_details',{}).get('reasoning_tokens',0),'not 800 non-thinking tokens')
                print('RESULT',arm,t,stream['ttft_s'],stream['e2e_s'],flush=True)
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
