"""Short T404/T406 Phase 10 cohort. Reuse the sealed T401 single-resident guards."""
import json,sys,os,types,re,shutil,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from build10 import base,stage,modes,DUAL,DUAL_PINS,SERIAL_PINS,DEST,tree,need,sha,change
from install_p150 import stamp
import p150_service as svc
p9={**SERIAL_PINS,**DUAL_PINS}
fast={'speed2':'84456137d35dfbc26b3962e472de898a77173e6aafd1a324502a91ccc891f94b','speed':'54a3f1a5f2d3dcd14897c7ee4030803304cbdf7983aae8d2e0e8dde231287c03','ram2':'ebb5fe225e6221e9d99a0c406d371ee41edc127dccb6984ae63673b22a7a4d79','iq2-dual':'b586ee9b14094db474c7b2030bffd121f340289767aaff60a7171bd56dcbea7a'}
variants={'p9':p9,'fast':fast,'audit10':{'speed2':'4b61abd32a6c13f05f7779372aa2fcb01cedcc96d6859a74faaef2f37648bfb2','iq2-dual':'e25d74fd45ddf7f643f936eb720f8bfda548d2e0d73846087ae511a53f62f839'}}
variants['auditFull']={'speed2':'3d521eb88419ee3db1b96006ce867e5411198e24864e33aa21d607e8fb8ea630','iq2-dual':'a215dbb825a000400d1d3073c57af9a98ff60124ea63423e8e73682ccde831bb'}
checkpin='6024991b524e282e401dd43677efb6e3440b0ea1b5c5b9c959ce0c5270eedacb'

def tapped(mode):
    file=DEST/mode/pyfile
    need(sha(file)=='0453f04004ab9d79ca638a814e6c2b161f6ed95b5c0bffaad09de26470370ff3','protocol parser')
    return change(file.read_text(),'                line = engine_line(line)', '''                line = engine_line(line)
                if line.startswith(('T ', 'BT ')):
                    import os
                    with open(os.environ['BH_PROTOCOL10'],'a',encoding='ascii') as sink:
                        print(line.strip(),file=sink)''')

def tap_hash(mode):
    import hashlib
    return hashlib.sha256(tapped(mode).encode()).hexdigest()

def prepare():
    if dev:return
    src=DEST/mode if variant=='p9' else stage/variant/mode/'runtime'
    shutil.copytree(src,runtime,symlinks=True)
    (runtime/pyfile).write_text(tapped(mode));candidate(mode)

def token_receipt(sub,name,r):
    if dev:return
    lines=(sub/'protocol').read_text().splitlines();prev=sum(len(json.loads(p.read_text())) for p in sub.glob('*.ids'))
    ids=[]
    for line in lines:
        f=line.split();need((f[0]=='T' and len(f)==2) or f[:2]==['BT','0'],'stream framing')
        ids.extend(map(int,f[1:] if f[0]=='T' else f[2:]))
    seq=ids[prev:];need(len(seq)-r['tokens'] in ((0,1) if r['stop']=='stop' else (0,)) and all(x>=0 for x in seq),'token count '+name)
    with (sub/(name+'.ids')).open('x') as f:json.dump(seq,f)

def candidate(mode):
    old,pack,verify=svc.artifacts(mode);expect=variants[variant][mode]
    exe=runtime/'bin/basalt'
    expected={**tree(old.parents[1]),'bin/basalt':expect}
    if not dev:expected[pyfile]=tap_hash(mode)
    need(tree(runtime)==expected,'phase10 candidate drift')
    watched={p:stamp(p) for p in (exe,runtime/pyfile)}
    def guard():
        verify();need(all(stamp(p)==v for p,v in watched.items()),'changed candidate')
    return exe,pack,guard

def make(label):
    global variant,dev,runtime,pyfile,mode,root
    dev=label=='audit';mode,variant=('speed2','fast') if dev else label.split('.')[:2]
    need(mode in modes and variant in variants,'mode')
    source=here/'matched9.py';need(sha(source)=='306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027','T401 guard drift')
    s=change(source.read_text(),'exe,pack,verify=svc.artifacts(mode)','exe,pack,verify=candidate(mode)')
    s=change(s,'audit_gate();runs=', 'gate10();runs=');s=change(s,'audit_gate();root.mkdir','gate10();root.mkdir')
    s=change(s,"script=lab/'probes/engine_a/client.py' if dev else base/ref/'workload.py'","script=lab/'probes/engine_a/client.py' if dev else here/'short10.py'")
    s=change(s,"    svc.check_port(svc.PORT)","    tune(argv,extra)\n    svc.check_port(svc.PORT)")
    s=change(s,'    opts=[\'RuntimeMaxSec=3600\'',"    prepare()\n    opts=['RuntimeMaxSec=900'")
    s=change(s,"                print('RECEIVED'","                token_receipt(sub,name,rows[name])\n                print('RECEIVED'")
    m=types.ModuleType('phase10');m.prepare=prepare;m.token_receipt=token_receipt;m.__file__=str(Path(__file__).resolve());m.candidate=candidate;m.gate10=gate10;m.tune=tune
    exec(compile(s,'T401-guard','exec'),vars(m))
    m.setup('audit' if dev else DUAL.get(mode,mode))
    m.task='T404' if dev else 'T406';m.root=root=base/m.task/label;m.unit='p150-check10.service'
    m.schedule=[(mode,'dev' if dev else 'forward')]
    pyfile='serve/engine/process_run.py'
    runtime=stage/'fast/speed2/runtime' if dev else root/'runtime'
    if not dev:
        from short10 import suite10
        m.plan,m.pin=suite10()
        if label.endswith('.suffix4') or variant=='auditFull':m.plan['plans']['forward']=m.plan['plans']['forward'][:4]
        if label.endswith('.suffix4'):
            # Extra explicit flags are rendered inline, require both on this arm only.
            import inspect
            code=change(inspect.getsource(m.A.check_logs),'GiB max-running=1','GiB suffix-draft=4 max-running=1 verify-window=8')
            m.A=types.SimpleNamespace(**vars(m.A))
            exec(compile(code,'T406-suffix-logs','exec'),vars(m.A))
    return m

def gate10():
    if not dev:need(checkpin and sha(stage/'audit/complete.json')==checkpin,'audit gate')

def tune(argv,env):
    if not dev:env['BH_PROTOCOL10']=str(root/'0/protocol')
    if variant.startswith('audit'):env['BASALT_BH_ROUNDS']='1'
    if root.name.endswith('.suffix4'):
        need(variant=='audit10','suffix tuning mode');argv[-2:-2]=['--spec','8','--suffix-draft','4']

if __name__=='__main__':
    os.umask(0o077);label,action=sys.argv[1:];m=make(label)
    if action=='inside':m.inside()
    elif action=='launch':m.launch(label)
    elif action=='check':print(m.schedule,m.pin)
    else:raise ValueError(action)
