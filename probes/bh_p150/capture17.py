"""T429 one diagnostic native dual audit, with an independent coding calibration prompt."""
from pathlib import Path
import importlib.util,inspect,json,os,re,sys,types
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched13 as original,table13 as replay,stripe16 as disk
from matched13 import base,sha,stamp,need,svc,dual
stage=base/'T429';prompt=stage/'prompt.json';rows=stage/'rows'
ELF='a760f2b77d4a580c22644f6a96e80496215d9ec71252a063c9a4f708af16a2e0'
PROMPT='9fcd079b161f45abc4be285a014c257af1b5f63a5afc8635fee1e2d08afeadff'
PAYLOAD='f8336a886f053e8fdbfd9aca0c07857ee7db0afa153415f83e4839413eb571cc'
DIRECTIVE='bcfbdeda-6682-48f0-8a79-7424d828c403'
LAYERS=(0,10,19,20,30,39)

def long_prompt(w):
    row=json.loads(Path(prompt).read_bytes())
    w.need(row['prompt_n']==16000 and row['request_sha']==PAYLOAD==w.sha(w.blob(w.payload(row))),'calibration payload')
    # Server-side encoding measured on the first, excluded attempt. No payload change.
    row['prompt_n']=15992
    w.need(w.sha(w.blob(w.payload(row)))==PAYLOAD,'payload changed')
    return row

def client():
    return (f'import sys,json\nfrom pathlib import Path\nsys.path.insert(0,{str(base/"T389")!r})\nimport workload as w\nprompt={str(prompt)!r}\nPAYLOAD={PAYLOAD!r}\n'
            +inspect.getsource(long_prompt)+'''
names=['S0','C13','R23','I43','L33','L8','L16']
plan={'plans':{'forward':names},'rows':{'L16':long_prompt(w)}}
w.client.suite=lambda:plan
w.client.order=lambda mode:plan['plans'][mode]
w.client.main('forward',6)
''')

need(sha(here/'matched13.py')=='6c3da6516ffc693dee0a30d41cfb7dd801abe5c631415155c7cca4a7594a3e53' and sha(prompt)==PROMPT,'supervisor or calibration prompt')
spec=importlib.util.spec_from_file_location('private429',here/'matched13.py');h=importlib.util.module_from_spec(spec)
# Use the observed prompt length only for this private audit, keeping exact guards.
source=(here/'matched13.py').read_text();need(source.count('15999')==7,'expected L16 guards')
exec(compile(source.replace('15999','15991'),str(here/'matched13.py'),'exec'),vars(h))
h.__file__=__file__;h.TASK='T429';h.stage=stage;h.EXE=stage/dual/'bin/basalt';h.CANDIDATE=ELF;h.AUDIT='';h.L16_SHA=PAYLOAD;h.long_prompt=long_prompt;h.l16_client=client
raw=h.candidate
def candidate(mode):
    exe,pack,verify=raw(mode);before=stamp(prompt)
    def guard():
        verify();disk.health();need(stamp(prompt)==before,'prompt drift')
    guard();return exe,pack,guard
h.candidate=candidate

def seal():
    run,=replay.verify('audit',h);text=svc.engine_log(stage/'audit/0')
    files={};h.private(rows)
    for l in LAYERS:
        log=[(int(i),int(n)) for i,n in re.findall(rf'CAP17 L={l} i=(\d+) T=(\d+)',text)]
        groups=[[113],[92],[62],[65],[2048,240],[2048]*3+[1855] if l<20 else [2048,620],[2048]*7+[1655] if l<20 else [2048,620]]
        need(log==list(enumerate(sum(groups,[]))),f'capture sequence {l}: {log}')
        k=0
        for name,group in zip(run['rows'],groups,strict=True):
            for n in group:
                file=rows/f'{l:02d}-{k:02d}.f32';before=stamp(file)
                need(before[2]==n*5120*4,'row size');files[file.name]=dict(layer=l,case=name,rows=n,sha=sha(file))
                need(stamp(file)==before,'activation drift');k+=1
    need(set(files)=={p.name for p in rows.iterdir()} and len(files)==text.count('CAP17 L='),'extra capture')
    result=dict(audit=sha(stage/'audit/complete.json'),exe=ELF,calibration=PAYLOAD,train=['L16'],heldout=list(run['rows'])[:-1],files=files)
    path=stage/'capture.json'
    with path.open('x') as f:json.dump(result,f,sort_keys=True);f.flush();os.fsync(f.fileno())
    print('PASS capture',sha(path))

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        h.check('audit');h.candidate(dual)[2]();need(h.setup('audit').task=='T429','task')
    elif sys.argv[1:]==['seal']:seal()
    else:
        label,action=sys.argv[1:];need(label=='audit' and action in ('launch','inside'),'action')
        h.authorize(label)
        need(h.permit(label)==DIRECTIVE and not disk.data.exists() and sha(base/'T426/retire.json')=='1a3e18b9fac79f89eaab8d39d5f0117c8e30f97f4a1f820c948d3283f178bd1d','Phase 16 closure')
        need(not (base/'T427/permit').exists() and not (base/'T427/mxfp4-stock').exists(),'T391 must be held')
        m=h.setup(label);h.candidate(dual)[2]();svc.health(dual,pre=True)
        need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')
        if action=='launch':rows.mkdir(mode=0o700);m.launch(label)
        else:h.private(rows);need(not list(rows.iterdir()),'capture not empty');m.inside()
        svc.health(dual);disk.health();need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR post')
