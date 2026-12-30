"""T436: private STQ 2.250 runtime with T389 frozen controls. --check has no device or service access."""
import inspect,json,os,re,stat,sys,time,types
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from matched13 import base,need,sha,svc,DEST,change,stamp,transfers,private,headroom
from matched15 import inactive,chunks
import contract18 as c
TASK='T436';stage=base/TASK;LABELS={'audit':262144,'speed':8192,'stock':8192,'long':262144}
NEXT='0cdb7271-d727-4f90-b79f-50b82d91aec7'  # T436 second window; replay provenance only after expiry.
SERVICE='359b29f96fbba88adaf35d440c99e3961999c4a8f81bb29965e404623cc990c6'
APPROVAL='6e53c699-d925-4829-a903-0e5f6721a584'
AUDIT='4b5a463ed6cead698bf8c0235b4800228dec2ef07f9c1993334c8ebb24011492'

def permit(label):
    need(not (stage/'postflight.json').exists() and NEXT and NEXT!=APPROVAL and label in ('stock','long'),'18D continuation not authorized')
    private(stage);p=stage/'permit';before=stamp(p)
    need(before[2]<300 and stat.S_IMODE(p.stat().st_mode)==0o600,'18D approval required')
    row=json.loads(p.read_bytes());need(before==stamp(p) and row==dict(mailbox=NEXT,until=row['until'],label=label,elf=c.CANDIDATE) and 1798424580<=time.time()<row['until']<=1798427070,'permit stale or mismatched')
    return row['until']

def authorize(label):
    until=permit(label);inactive();print('APPROVED',label,NEXT,c.CANDIDATE,until,flush=True)

def candidate(mode):
    exe,pack,guard=c.artifacts(mode);prior=svc.artifacts(svc.STOCK if mode==c.SOLO else 'speed2')[2]
    def verify():guard();prior()
    verify();return exe,pack,verify

def verify_engine(mode,sub,exe,pack,pids,cards,ctx,dev):
    pid,=pids;need((Path('/proc')/str(pid)/'exe').samefile(exe) and str(pack) in svc.binding.check_fds(pid,cards),'image/pack')
    text=svc.engine_log(sub);need(f'context {ctx} tokens ' in text,'context')
    if mode==c.DUAL:
        need(len(cards)==text.count('BH bound slot=')==text.count('GRID id=')==2 and all(card.log_line(i) in text and f'GRID id={i} usable=120 selected=120' in text for i,card in enumerate(cards)),'binding')
    c.geometry(text,mode,audit=dev,startup=True,ram=140)

def patch_logs(m):
    a=types.SimpleNamespace(**vars(m.A));g=a.g=types.SimpleNamespace(**vars(a.g))
    code=inspect.getsource(g.placements)+'\n'+inspect.getsource(g.budget_metrics)
    code=change(code,'(30|31)',r'(\d+)');code=change(code,'299151360','451522560',2)
    code=change(code,'(ram == limit or (limit == 222 and 210 <= ram < limit))','ram == 140 and limit == 141')
    code=change(code,'50 <= slots <= 60','0 < primary < slots <= 54')
    code=change(code,', exact_t181=primary == 31 and slots == 55 and ram == limit','')
    exec(compile(code,'T436-placements','exec'),vars(g))
    code=inspect.getsource(a.placement_history)+'\n'+inspect.getsource(a.check_logs)
    code=change(code,'50<=n<=60','0<m<n<=54');code=change(code,"tier['ram']==(192 if BUDGET=='53.50' else 213)","tier['ram']==140 and BUDGET=='59.50'")
    code=change(code,'context 8192 tokens',f'context {m.ctx} tokens');code=change(code,'ctx=8192 ple-io=',f'ctx={m.ctx} ple-io=')
    code=change(code,"    match(r'ready +",f"    match(r'weights +loaded, ctx={m.ctx} images=off',front)\n    match(r'ready +")
    code=change(code,'reserve=2304MiB resident-budget=', 'reserve=2304MiB diag-tier-ram=140 diag-tier-vram=54 resident-budget=')
    exec(compile(code,'T436-logs','exec'),vars(a));m.A=a

def details(m,raw,text,mode):
    result=dict(shape=list(c.geometry(text,mode,audit=m.dev,ram=140)))
    if mode==c.DUAL:result.update(raw(text,mode))
    if m.dev:
        chunks(m,text,result['exact'])
    else:
        sizes=[int(x) for x in re.findall(r'prefill chunk of (\d+) tokens',text)]
        need(len(sizes)==text.count('prefill chunk of ') and 'BH TILED' not in text,'prefill logs')
        need(any(sizes==[t for name in m.plan['plans'][order] for t in (split if name=='L2' else [m.plan['rows'][name]['prompt_n']-1])] for _,order in m.schedule for split in ([2046],[1024,1022])),'STQ chunking')
        result['chunks']=sizes
    if m.dev:
        result.update(transfers(text));need(result['images']==80 and result['words']==4800,'writer coverage')
        result['occupancy']=[list(map(int,x)) for x in re.findall(r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)',text)]
    else:need(not any(x in text for x in ('BH NOC','BH BYTE','BH150R','BH occupancy','BH DIFFER')),'diagnostics')
    return result

def setup(label, *, replay=False):
    backup=stage/'prior-service.py'
    service=backup if replay and backup.exists() else Path(svc.__file__)
    need(label in LABELS and sha(service)==SERVICE,'label/service drift')
    for file,pin in [('matched9.py','306361f6571d606031fa492ad58db2b4d1b5c4236d127ebbeddadb8d121a9027'),('matched15.py','9b9d425a9c32a72ec86a43ac8e67591d277a7b4dd31c1bcda11148ddf9742a22'),('audit10b.py','5fbff55d285b510e3114bcefb85ccd8fce60c34b95e5fc62f8598e2e9aebd3af'),('../engine_a/client.py','de0b37ba5358d8ef70133357ab6457640078d32a4b1802f86fb8170a9dc1a24e')]:need(sha(here/file)==pin,file)
    s=(here/'matched9.py').read_text()
    s=change(s,'exe,pack,verify=svc.artifacts(mode)','exe,pack,verify=candidate(mode)')
    s=change(s,'cards=svc.select_cards(mode)',"guard_mode=svc.STOCK if mode==single else 'speed2';cards=svc.select_cards(guard_mode)")
    s=change(s,'svc.health(mode,','svc.health(guard_mode,',3)
    s=change(s,'extra=dict(BASALT_BH_BANK=str(svc.bank_path(mode))','extra={} if mode==single else dict(BASALT_BH_BANK=str(BANK)')
    s=change(s,'svc.ready(server,key,svc.PORT)',"svc.ready(server,key,svc.PORT,'basalt','off')")
    s=change(s,'svc.verify_engine(mode,sub,exe,pack,pids,cards)','verify_engine(mode,sub,exe,pack,pids,cards,ctx,dev)')
    s=change(s,";b.check_fds(ids['engine'],cards)",";need(str(pack) in b.check_fds(ids['engine'],cards),'pack fd')")
    s=change(s,"            need(any(pf and l==layer and t>2048 and h==0 for pf,l,t,h,mask,rows in exact),'boundary fallback')",'')
    s=change(s,"    need({(v['primary'],v['slots']) for v in stats['attachments']}==({(16,35)} if single=='iq2' else {(30,55)}),'dynamic attachments')", "    need(all(v['primary']==tier['primary'] and v['primary']<v['slots']<=54 for v in stats['attachments']),'attachments')")
    s=change(s,"    need(svc.psutil.virtual_memory().available>=74*svc.GIB,'headroom')","    headroom('PRESTART',80)")
    s=change(s,"        print('TT',*[int(svc.read(t)) for t in sensors],*hs,flush=True)","""        headroom('AVAILABLE',12);permit(root.name)
        temps=[int(svc.read(t)) for t in sensors]
        need(all(0<t<80000 for t in temps),'card temperature')
        print('TT',*temps,*hs,flush=True)""")
    s=change(s,'    key=secrets.token_hex(32)',"    authorize(root.name);headroom('ADMIT',80)\n    key=secrets.token_hex(32)")
    s=change(s,"A.g.sample(cg,'post')", "A.g.sample(cg,'post');inactive()\n            need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR post')\n            for bound in all_cards:svc.card_health(bound,idle=True)")
    s=change(s,"        with (root/'complete.json').open", "        need(len({tuple(x['shape']) for x in runs})==1,'unmatched placements')\n        with (root/'complete.json').open")
    s=change(s,'RuntimeMaxSec=3600','RuntimeMaxSec=1800')
    m=types.ModuleType('stq18');m.__file__=str(Path(__file__).resolve());m.BANK=c.BANK
    m.authorize,m.inactive,m.headroom,m.permit=authorize,inactive,headroom,permit;m.candidate,m.verify_engine=candidate,verify_engine
    exec(compile(s,'T436-supervisor','exec'),vars(m));m.setup('audit' if label=='audit' else 'speed')
    m.task,m.root,m.unit,m.ctx=TASK,stage/label,'p150-matched436.service',LABELS[label]
    m.single,m.dual=c.SOLO,c.DUAL
    m.SERIAL_PINS,m.DUAL_PINS={c.SOLO:c.PINS[c.SOLO]},{c.DUAL:c.CANDIDATE}
    m.schedule=[(c.DUAL,'dev')] if m.dev else [(c.DUAL,'forward'),(c.DUAL,'reverse')]
    if label=='speed':m.schedule=[(c.SOLO,'forward'),*m.schedule,(c.SOLO,'reverse')]
    if label=='stock':m.schedule=[(c.SOLO,'reverse')]
    need(m.ref=='T389' and m.A.BUDGET=='59.50','controls')
    def gate():
        if not m.dev:
            path=stage/'audit/complete.json';need(AUDIT and sha(path)==AUDIT,'need sealed 262K parity')
            run,=json.loads(path.read_bytes())['runs'];need(run['exe']==c.CANDIDATE and run['images']==80 and run['words']==4800 and run['exact'] and run['arm']==c.DUAL,'wrong audit')
    m.audit_gate=gate;patch_logs(m);original=m.A.argv_for
    def argv_for(sub,pack):
        argv=original(sub,pack);argv[argv.index('--max-context')+1]=str(m.ctx);argv[-4:-4]=['--diag-tier-ram','140','--diag-tier-vram','54']
        need(argv[argv.index('--alias')+1]=='basalt' and argv[argv.index('--vision')+1]=='off' and argv[-3]=='59.50' and pack==c.s.dest,'protocol')
        return argv
    m.A.argv_for=argv_for;raw=m.details;m.details=lambda text,mode:details(m,raw,text,mode)
    return m

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        for mode in c.PINS:c.artifacts(mode)[2]()
        for label in LABELS:
            m=setup(label);print(label,m.schedule,m.A.argv_for(m.root/'0',c.s.dest)[-18:]);need(m.A.flags()['requested_budget_bytes']==63887638528,'budget')
    else:
        label,action=sys.argv[1:];need(action in ('launch','inside'),'action');permit(label);m=setup(label);m.audit_gate();authorize(label)
        if action=='inside':m.inside()
        else:m.launch(label)
