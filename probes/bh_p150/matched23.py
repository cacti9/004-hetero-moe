"""T450. Reuse T436's cgroup, observers, locks and frozen clients. Only explicit per-label permits run live."""
import inspect,json,os,re,stat,sys,time,types
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched22 as prior,matched18 as h,build23 as b,test23,request19
from matched22 import svc,base,c,d,need,sha,stamp,change
T=base/'T450'; MAIL='e79c11cc-7148-4924-ada3-c1c272829fcb';SERVICE='4f8088f03c766310a74e0b3f5d4616aa2b24fac5d6657f13f12e1ddc6ae3e2c1'
receipts={b.STQ:'f6a3a45f20144e25d063ee9af933705ed981f12e70a23171aa892463e0f6db67',b.IQ:'b62bb4dfd661e669c611ed6561b36a7ce1e550f87a0c5d292e72424d36211c70'}
labels={'stq':('audit','pair','base34','tile34'),'iq':('audit','basepair','pair','base34','tile34')}
LONG=[4398,8192,8192,8192,5147];PLAN='7627fffa1f0481c3fb7b413fea07d95102c62a87512597f961d169007c6672a0'

def which(label):
    key,kind=label.split('-');need(kind in labels[key],'scope');mode=b.STQ if key=='stq' else b.IQ
    return mode,kind,not kind.startswith('base')

def permit(label):
    h.private(T);p=T/'permit';st=stamp(p);obj=json.loads(p.read_bytes());until=obj['until'];mode,kind,tiled=which(label)
    need(stamp(p)==st and stat.S_IMODE(p.stat().st_mode)==0o600 and not (T/'closed.json').exists() and obj==dict(mailbox=MAIL,label=label,until=until,runner=sha(Path(__file__))) and 0<until-time.time()<=1800,'closed gate')
    return until

def authorize(label):
    end=permit(label);h.inactive();d.health();print('APPROVED',label,MAIL,end,flush=True)

def artifacts(mode,tiled):
    exe,pack,guard=svc.artifacts(mode,262144);folder=b.T/mode;receipt=b.T/('cpu-'+mode)/'build.json'
    need(svc.CANARY_RELEASED and svc.bank_path(mode)==c.BANK and sha(receipt)==receipts[mode] and sha(Path(svc.__file__))==SERVICE,'release drift')
    data=json.loads(receipt.read_bytes());need(sha(exe)==data['control'] and data['elf']==test23.pins[mode] and b.tree(folder)=={**b.tree(exe.parents[1]),'bin/basalt':data['elf']},'T449 drift')
    if tiled:exe=folder/'bin/basalt'
    watch={p:stamp(p) for p in [Path(svc.__file__),receipt,exe,Path(__file__)]}
    def verify():
        guard();need(all(stamp(p)==v for p,v in watch.items()),'changed runtime')
    verify();return exe,pack,verify

def geometry(text,mode,dev,start=False):
    if mode==b.STQ:return list(c.geometry(text,mode,audit=dev,startup=start,ram=140))
    rows=[tuple(map(int,m)) for m in re.findall(r'BH homes L=(\d+) primary=(\d+) ram=(\d+) file=(\d+) card=75 RAM_ranks=(\d+):54,130:(\d+)\n',text)]
    p=rows[0][1];n=int(re.search(r'VRAM expert tier (\d+) of 384 experts per layer \(',text)[1]);need(0<p<=30 and 50<=n<=60,'IQ1 placement')
    need(rows==[(i,p,213,96-p,p,p+287) for i in range(40)] and all(f'BH parity L={i} slot={i%2} first={75*(i//2)} count=75' in text for i in range(40)),'IQ1 holes')
    need(text.count('BH loaded width=75 bytes=59719680000 ')==1 and sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ',text))==['0','1'],'IQ1 load');return [p,n,213]

def verify_engine(mode,sub,exe,pack,pids,cards,ctx,dev):
    pid,=pids;paths=svc.binding.check_fds(pid,cards);need((Path('/proc')/str(pid)/'exe').samefile(exe) and str(pack) in paths,'engine')
    if mode==b.STQ:svc.stripe.descriptors(paths)
    text=svc.engine_log(sub);need(ctx==262144 and f'context {ctx} tokens ' in text and len(cards)==text.count('BH bound slot=')==text.count('GRID id=')==2 and all(card.log_line(i) in text and f'GRID id={i} usable=120 selected=120' in text for i,card in enumerate(cards)),'binding')
    geometry(text,mode,dev,True)

def details(m,raw,text,mode,kind,tiled):
    result=dict(shape=geometry(text,mode,m.dev),**raw(text,mode))
    chunks=[(int(n),int(k or 0),int(l or 40)) for n,k,l in re.findall(r'prefill chunk of (\d+) tokens(?:, (\d+) of them to layer (\d+))?:',text)]
    sizes=result['chunks']=[n for n,k,l in chunks];need(len(sizes)==text.count('prefill chunk of '),'unparsed chunk')
    if m.dev:need(sizes==[113,92,62,65,2288,7999]+LONG,'audit chunks '+str(sizes))
    elif kind.endswith('34'):need(sizes==LONG and result['exposure'][3]==4734840,'synthetic geometry')
    else:need(any(sizes==[t for name in m.plan['plans'][order] for t in (split if name=='L2' else [m.plan['rows'][name]['prompt_n']-1])] for _,order in m.schedule for split in ([2046],[1024,1022])),'T389 chunking')
    layers=[]
    for n,k,l in chunks:
        need(0<n<=8192 and 0<=k<=n and l in (20,40),'split')
        if n in (4398,5147,7999,8192):need((l,n-k)==(20,0 if n==8192 else 2668),'compressed layers')
        layers.extend((i,n if i<l else n-k) for i in range(40) if i<l or k<n)
    if mode==b.STQ:
        rows=[list(map(int,x)) for x in re.findall(r'STQ22 BYTES async=(\d+),(\d+) prompt=(\d+),(\d+)',text)]
        need(text.count('STQ22 DIRECT records=7680 alignment=4096')==1 and len(rows)==text.count('STQ22 BYTES')>0 and min(rows[-1])>0,'direct traffic')
        need(all(all(x<=y for x,y in zip(a,z)) for a,z in zip(rows,rows[1:])),'stripe counters');result['stripe']=rows[-1]
    if not m.dev:
        need(not any(x in text for x in ('BH TILED','BH NOC','BH BYTE','BH occupancy','BH EXACT')),'benchmark diagnostics');return result
    result.update(h.transfers(text));need(result['images']==80 and result['words']==4800,'writer coverage')
    tiles=result['tiles']=[list(map(int,x)) for x in re.findall(r'BH TILED L=(\d+) T=(\d+) tiles=(\d+) calls=(\d+) hits=(\d+) quarters=(\d+)',text)]
    need(len(tiles)==text.count('BH TILED') and [(l,n) for l,n,*_ in tiles]==[(l,n) for l,n in layers if n>2048],'tile layers')
    # Empty selections are zero-filled without a worker job. The C++ loop checks
    # accepted == count_if(ids) before the global mask/weighted merge checks.
    for j,(l,n,k,calls,hits,q) in enumerate(tiles):
        need(k==(n+2047)//2048 and 0<=calls<=k and calls<=hits<=6*min(n,calls*2048) and q==4*hits,'tile counts')
        if j<80:need(calls==k and 0<hits<6*n,'T389/L33 full tile coverage')
    for i in (0,1):
        remainder=result['logical'][i][1]-sum(row[4] for row in tiles if row[0]%2==i)
        need(0<remainder<=6*sum(n for l,n in layers if l%2==i and n<=2048),'logical hits')
    boundaries=(0,19,20,39);seen=[];exact=result['exact'];need(len(exact)==text.count('BH EXACT'),'unparsed exact')
    for pf,l,n,hits,mask,rows in exact:
        if pf and n>2048:
            sample={0,n//2,n-1}|set(range(2047,n,2048))|set(range(2048,n,2048));need(rows==len(sample) and 0<=hits<=mask,'seams');seen.append((l,n,hits))
    need(seen==[(l,n,x) for l,n,k,calls,x,q in tiles if l in boundaries] and {2288,2668,7999,8192}<={n for l,n,x in seen if 0<x<6*n},'missing tile verification')
    result['occupancy']=[list(map(int,x)) for x in re.findall(r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)',text)]
    need(all(row[-1]==0 for row in result['occupancy']),'placement conflict');return result

def cold(cards,fds,label):
    authorize(label);deadline=time.monotonic()+180
    while max(int(f.read_text()) for f in Path('/sys/class/nvme').glob('nvme*/hwmon*/temp*_input'))>=64000:
        need(time.monotonic()<deadline,'NVMe not cool');time.sleep(3);authorize(label)
    svc.health(b.IQ,pre=True,cards=cards);prior.canary(cards,fds);authorize(label)

def patch(s,mode,kind,tiled):
    s=change(s,"    sp.run(['sha256sum','--quiet','-c',base/ref/'start.sha256'],cwd=lab,check=True)","    frozen23()")
    s=change(s,'        audit_gate();runs=', '        global fds23\n        fds23=(lock.fileno(),old.fileno())\n        audit_gate();runs=')
    s=change(s,'    sensors=[next(', '    cold23(cards,fds23,root.name)\n    sensors=[next(')
    s=change(s,"        headroom('AVAILABLE',12);permit(root.name)","        headroom('AVAILABLE',12);permit(root.name);disk23()")
    if mode==b.STQ:s=change(s,'    if dev:extra.update(', '    extra["BASALT_STQ_STRIPE"]=stripe23\n    if dev:extra.update(')
    else:s=change(s,"v['slots']<=54","v['slots']<=60")
    if tiled:s=change(s,'cut==6*sum(t for t in sizes if t>2048)','cut==0 and max(sizes)<=8192')
    elif kind=='base34':
        s=change(s,'all(p>=k>0 for c,f,k,p,*_ in peer)','all((p==k==0 if f else p>=k>0) for c,f,k,p,*_ in peer)')
        s=change(s,'0<pf<=nf-cut','0==pf==nf-cut');s=change(s,'min(pair)>0','pair[0]>0 and pair[1]==0')
    s=change(s,'0<int(dup[0])<=int(dup[1])','0<=int(dup[0])<=int(dup[1])' if kind.endswith('34') else '0<int(dup[0])<=int(dup[1])')
    s=change(s,"                client=sp.Popen([str(A.g.config.PYTHON),'-IB',str(script),order,str(j)]", """                bonus=dev and name=='L8'
                args=[str(base/ref/'workload.py'),'reverse','15'] if bonus else [str(script),order,str(j)]
                if name=='long':args=[str(Path(__file__).resolve()),root.name,'client',str(j)]
                client=sp.Popen([str(A.g.config.PYTHON),'-IB',*args]""")
    s=change(s,"                data=(sub/f'{j:03}.json').read_bytes()", """                if bonus:
                    need(j==5 and not (sub/'005.json').exists(),'L8 index');(sub/'015.json').rename(sub/'005.json')
                data=(sub/f'{j:03}.json').read_bytes()""")
    return s

def synthetic():
    path=base/'T440/requests.json';need(sha(path)==PLAN and sha(here/'request19.py')=='178101f06333834e994a064398ab63cdf3909a48ea09bae7e815bb3d59ad0afd','T440')
    row=json.loads(path.read_bytes())['rows']['long'];need(row['cap']==16 and row['prompt_n']==34122 and request19.sha(request19.blob(request19.payload(row)))==row['request_sha'],'synthetic');return row

def client(label,j):
    permit(label);need(Path.cwd()==T/label/'0' and j==(6 if label.endswith('audit') else 0),'stream scope')
    cl=request19.client;names=['unused']*j+['long'];cl.suite=lambda:dict(plans={'long':names},rows={'long':synthetic()});cl.order=lambda name:names;cl.payload=request19.payload;cl.main('long',j)

def first_prompt_history(a,stq):
    # The very first request can release and re-grow the extension before
    # basalt emits its first prompt summary. Only accept identical placement
    # after exactly the five recorded T440 chunks; never a second startup.
    import engine_a_guard
    code=inspect.getsource(engine_a_guard.placement_history)
    if stq:code=change(code,'50<=n<=60','0<m<n<=54')
    code=change(code,'    for line in text.splitlines():', '''    chunks=[]
    for line in text.splitlines():
        if 'prefill chunk of ' in line:chunks.append(int(line.split('prefill chunk of ')[1].split()[0]))''')
    code=change(code,"need(completed>0,'second startup attachment')", "need(completed>0 or (len(history)==2 and history[0]==history[1] and chunks==[4398,8192,8192,8192,5147]),'unexpected first-prompt attachment')")
    exec(code,vars(a))

def setup(label):
    mode,kind,tiled=which(label);need(sha(here/'matched18.py')=='4d12f420e399dde1b5a7cd9238355588789f5973b4da8d943ef2537fcba8c008','supervisor')
    code=change(inspect.getsource(h.setup),"    exec(compile(s,'T436-supervisor'","    s=patch23(s);m.frozen23,m.cold23,m.disk23,m.stripe23=frozen23,cold23,disk23,stripe23\n    exec(compile(s,'T436-supervisor'")
    code=change(code,'raw=m.details;m.details=lambda text,mode:details(m,raw,text,mode)','m.raw23=m.details')
    if mode==b.IQ:
        code=change(code,"    m.A.argv_for=argv_for;m.raw23", "    m.A.argv_for=iq_args(original);m.raw23")
    def iq_args(fn):
        def args(sub,pack):
            argv=fn(sub,pack);argv[argv.index('--max-context')+1]='262144';return argv
        return args
    g=dict(vars(h),patch23=lambda s:patch(s,mode,kind,tiled),frozen23=prior.frozen,cold23=cold,disk23=d.health,stripe23=str(d.data),iq_args=iq_args)
    if mode==b.IQ:
        def iq_logs(m):
            a=types.SimpleNamespace(**vars(m.A));guard=a.g=types.SimpleNamespace(**vars(a.g))
            placements=change(inspect.getsource(guard.placements),'(30|31)',r'(\d+)')
            exec(placements,vars(guard))
            code=inspect.getsource(a.placement_history)+'\n'+inspect.getsource(a.check_logs)
            code=change(code,'context 8192 tokens','context 262144 tokens');code=change(code,'ctx=8192 ple-io=','ctx=262144 ple-io=')
            code=change(code,"    match(r'ready +","    match(r'weights +loaded, ctx=262144 images=off',front)\n    match(r'ready +")
            exec(code,vars(a));m.A=a
        g['patch_logs']=iq_logs
    exec(compile(code,'T450-supervisor','exec'),g);m=g['setup']('audit' if kind=='audit' else 'long',replay=True)
    m.task,m.root,m.unit,m.__file__='T450',T/label,'p150-matched450.service',str(Path(__file__).resolve());m.dual=mode
    m.permit,m.authorize,m.candidate,m.verify_engine=permit,authorize,lambda arm:artifacts(arm,tiled),verify_engine
    if mode==b.STQ:m.b=types.SimpleNamespace(**vars(m.b));m.b.check_fds=prior.descriptors
    m.schedule=[(mode,'dev')] if m.dev else [(mode,'long')] if kind.endswith('34') else [(mode,'forward'),(mode,'reverse')]
    if m.dev:
        extra=m.w.load();need(extra['plans']['reverse'][15]=='L8','L8 index');m.plan['plans']['dev'].extend(['L8','long']);m.plan['rows']['L8']=extra['rows']['L8']
    if kind.endswith('34'):first_prompt_history(m.A,mode==b.STQ)
    if m.dev or kind.endswith('34'):
        m.plan['rows']['long']=synthetic();m.plan['plans']['long']=['long'];m.A.client.payload=request19.payload
        m.pin=m.w.sha(m.w.blob([m.pin,m.w.PIN,PLAN])) if m.dev else PLAN
    def gate():
        if not m.dev:
            folder=T/(label.split('-')[0]+'-audit');p=folder/'complete.json';need(sha(p)==(folder/'accepted').read_text().strip(),'unsealed audit')
            r,=json.loads(p.read_bytes())['runs'];need(r['arm']==mode and r['exe']==test23.pins[mode] and r['images']==80 and r['words']==4800 and r['tiles'] and r['exposure'][-1]==0,'audit coverage')
    m.audit_gate=gate;m.details=lambda text,arm:details(m,m.raw23,text,arm,kind,tiled)
    return m

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        for key,kinds in labels.items():
            for kind in kinds:
                label=key+'-'+kind;m=setup(label);exe,pack,check=m.candidate(m.dual);check();m.A.g.config.ENGINE=exe;argv=m.A.argv_for(m.root/'0',pack)
                need(argv[0]==str(exe) and argv[2]==str(pack) and argv[argv.index('--max-context')+1]=='262144' and ('--diag-tier-ram' in argv)==(key=='stq'),'argv');print(label,m.schedule)
    elif len(sys.argv)==4 and sys.argv[2]=='client':client(sys.argv[1],int(sys.argv[3]))
    else:
        label,action=sys.argv[1:];need(action in ('launch','inside'),'scope');authorize(label);m=setup(label);m.audit_gate();m.candidate(m.dual)[2]()
        if action=='inside':m.inside()
        else:
            need(permit(label)-time.time()>900 and not m.root.exists(),'window');d.mounts();svc.health(m.dual,pre=True);svc.check_port(svc.PORT);h.headroom('ADMIT',80);m.launch(label);svc.health(m.dual,pre=True);authorize(label)
