"""T426 derivative of T416. --check and replay are CPU-only."""
import importlib.util,json,os,sys,types,re,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched14 as prior, stripe16 as disk
from matched14 import prev,replay,dual,sha,stamp,need,svc,mx,base,DEST,tree,service
stage=base/'T426';receipt=base/'T424/receipt.json'
ORIGINAL='359b29f96fbba88adaf35d440c99e3961999c4a8f81bb29965e404623cc990c6'
CANDIDATE='7484c31db4c9deae7bcb0c3081497165d8465ce6aa989a11913c2de7b9422fe7'
SEAL='d7c168344aeb79e1528e33bc9112cd173605f8e263616b65d35f6896ea9c0430'
AUDIT='56350b8727621cd2942a656f84f855eb349663c79ba8a546f41b6f988f63a8b9'
SPEED=''
LONG=''

def candidate(mode):
    need(mode==dual and sha(service)==ORIGINAL and sha(receipt)==SEAL,'service or receipt')
    need(sha(stage/'check.log')=='901fe027d9b4dad0fcb4237b138f404c1edc90d0cebac4ec885ffe3844c55e49','offline parity')
    current,pack,verify=svc.artifacts(dual);r=json.loads(receipt.read_bytes())
    need(sha(current)==prev.CANDIDATE and pack==disk.pack and svc.bank_path(dual)==disk.b.old,'T416 deployment')
    need(r['source']==mx.RECEIPT and r['path']==str(disk.data) and r['readback']==r['sha256'] and r['checks']==320,'stripe receipt')
    need(svc.command('findmnt','-nro','UUID','-T',str(disk.data))==svc.RESOURCE_FS and stamp(disk.data)==r['stamp'],'stripe identity')
    need(tree(stage/dual)=={**tree(current.parents[1]),'bin/basalt':CANDIDATE} and sha(h.EXE)==CANDIDATE,'candidate')
    watched={p:stamp(p) for p in [receipt,disk.data,service,h.EXE]}
    def guard():
        verify();disk.health();need(all(stamp(p)==s for p,s in watched.items()),'artifact drift')
    guard();return h.EXE,pack,guard

def descriptors(pid,cards):
    paths=svc.binding.check_fds(pid,cards);need(str(disk.data) in paths,'stripe fd missing');return paths

def setup(label):
    m=h.setup(label);raw=m.details
    def details(text,mode):
        res=raw(text,mode);logs=[list(map(int,p)) for p in re.findall(r'MX16 BYTES async=(\d+),(\d+) prompt=(\d+),(\d+)',text)]
        need(text.count('MX16 DIRECT stride=18800640 records=7680')==1 and len(logs)==text.count('MX16 BYTES')>0 and min(logs[-1][:2])>0,'striped I/O logs')
        need(all(all(x<=y for x,y in zip(a,b)) for a,b in zip(logs,logs[1:])),'counter order')
        res['stripe']=logs[-1];return res
    m.details=details
    def popen(argv,**kw):
        if str(argv[0])==str(h.EXE):
            need(kw['env']['BASALT_BH_BANK']==str(disk.b.old),'T416 bank');kw['env']['BASALT_MX_STRIPE']=str(disk.data)
        return sp.Popen(argv,**kw)
    m.sp=types.SimpleNamespace(**vars(sp));m.sp.Popen=popen
    m.b=types.SimpleNamespace(**vars(m.b));m.b.check_fds=descriptors
    original=m.A.snapshot
    def snapshot(*args):
        row=original(*args);row['read_sectors']=[int(Path('/sys/block/'+dev+'/stat').read_text().split()[2]) for dev in ('nvme0n1','nvme1n1')];return row
    m.A.snapshot=snapshot
    return m

spec=importlib.util.spec_from_file_location('native426',here/'matched13.py');h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
h.__file__=__file__;h.stage=stage;h.TASK='T426';h.EXE=stage/dual/'bin/basalt';h.CANDIDATE=CANDIDATE;h.AUDIT=AUDIT;h.candidate=candidate
protocol=types.SimpleNamespace(**vars(h));protocol.setup=setup

def compare(label):
    if label=='audit':
        # The first supervisor logged its final authorization check *after* PASS.
        # Verify the exact three checks and entire trace; retain the original bytes.
        import inspect
        path=stage/'audit/trace.log';lines=path.read_text().splitlines()
        need(sha(path)=='050553a3543bc89fa04ca36556009b4a7929ae46faa182432f8492c58830420c' and
             lines[-1]==f'APPROVED audit 02056777-1c99-463f-b2af-5241ba054bc9 {CANDIDATE}' and lines.count(lines[-1])==3,'postflight')
        src=h.change(inspect.getsource(replay.verify),'inspect.getsource(t.replay)',"h.change(inspect.getsource(t.replay),'trace[-1]','trace[-2]')")
        src=h.change(src,'resources(m, trace, h)','resources(m, trace[:-1], h)')
        g=dict(vars(replay));exec(compile(src,'T426-audit-replay','exec'),g);runs=g['verify'](label,protocol)
    else:runs=replay.verify(label,protocol)
    for r in runs:
        print('MX16',r['stripe']);sn=r['snapshots']
        for i,j in [('ready','last')]+([('S0','S2')] if label!='audit' else []):
            a,z=sn[i],sn[j];dt=(z['at']-a['at'])/1e9
            read=[(y-x)*512 for x,y in zip(a['read_sectors'],z['read_sectors'])];need(min(read)>0,'both physical drives')
            print(i,j,'MB/s',*[round(x/dt/1e6,2) for x in read])
    if label=='audit':return
    old=replay.verify(label);need([r['shape'] for r in old]==[r['shape'] for r in runs],'placement')
    print('T416 versus T426',label)
    for a,b in zip(old,runs,strict=True):
        need(a['mode']==b['mode'] and list(a['rows'])==list(b['rows']),'order');print(a['mode'],replay.t.speed(a),replay.t.speed(b))
    for k in replay.t.speed(old[0]):
        f=replay.st.harmonic_mean if k=='warm' else replay.st.mean
        a,b=[f(replay.t.speed(r)[k] for r in group) for group in (old,runs)]
        print(k,round(a,5),round(b,5),'change %',round(100*(b/a-1),4))

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        candidate(dual)[2]()
        for label in h.LABELS:h.check(label);need(setup(label).task=='T426','task')
    else:
        label,action=sys.argv[1:];need(label in h.LABELS,'phase')
        if action=='replay':compare(label)
        else:
            need(action in ('launch','inside'),'action');h.authorize(label);m=setup(label);m.audit_gate();candidate(dual)[2]()
            need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR');svc.health(dual,pre=True)
            if action=='launch':m.launch(label)
            else:m.inside()
            if action=='launch':h.authorize(label)
            svc.health(dual);disk.health();need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR post')
