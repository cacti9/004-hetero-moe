"""T440 diagnostic only. --check is offline. A fresh mailbox grant is required for either cold start."""
import json,os,re,shutil,stat,sys,time
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import matched18 as h
from matched18 import c,svc,need,sha,base
from build19 import stage,runtime,tree,DEST,firmware
from request19 import payload
APPROVAL=None  # Deliberately disarmed. Bind an explicit new answer AND its deadline after approval.
UNTIL=0
ELF='d9240d5560989899eb412d9a8d7002b8525806b35106696a8f8aa40d611ce221'
BUILD='3d10cf790e4dd960ddddbcc3015c5308d8a8560d7a81b389ba6dea35159556a0'
PLAN='7627fffa1f0481c3fb7b413fea07d95102c62a87512597f961d169007c6672a0'
CLIENT='178101f06333834e994a064398ab63cdf3909a48ea09bae7e815bb3d59ad0afd'
SERVICE='f69c9c157e3ba73b5a7ecfca4f8acc9e1ea05a6fe2743d7262b1eac0426d4612'
LABELS=('hi','long')

def permit(label):
    need(label in LABELS and APPROVAL and time.time()<UNTIL and not (stage/'closed.json').exists(),'19 hardware permission required')
    need(all(shutil.disk_usage(root).free>=60*svc.GIB for root in (Path.home(),stage)),'disk reserve')
    h.private(stage);p=stage/'permit';s=p.lstat()
    need(s.st_uid==os.getuid() and stat.S_ISREG(s.st_mode) and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600 and s.st_size<512,'permit owner')
    need(json.loads(p.read_bytes())==dict(mailbox=APPROVAL,until=UNTIL,elf=ELF,label=label,script=sha(Path(__file__))) and sha(Path(svc.__file__))==SERVICE,'19 permit drift')
    return UNTIL

def authorize(label):
    until=permit(label);h.inactive();print('APPROVED',label,APPROVAL,ELF,until,flush=True)

def candidate(mode):
    need(mode==c.DUAL and svc.bank_path(mode)==c.BANK,'T400 only')
    exe=runtime/'bin/basalt';orig,pack,guard=svc.artifacts(mode,262144)
    need(sha(stage/'build.json')==BUILD and sha(orig)==c.CANDIDATE and pack==c.s.dest,'T434 or diagnostic drift')
    r=json.loads((stage/'build.json').read_bytes())
    need(r['control']==c.CANDIDATE and r['diagnostic']==ELF and all(sha(Path(p))==v for p,v in r['sources'].items()),'build closure')
    need(tree(runtime)=={**tree(DEST/mode),'bin/basalt':ELF} and exe.read_bytes().count(firmware.read_bytes())==1,'runtime')
    stamps={p:h.stamp(p) for p in (exe,stage/'workload.py',stage/'requests.json',stage/'build.json')}
    def check():
        guard();need(all(h.stamp(p)==v for p,v in stamps.items()),'diagnostic stamp')
    check();return exe,pack,check

def details(text,mode,label):
    need('BH shutdown failure' not in text and 'BH19 observer error' not in text and text.count('BH parked all opened cards')==1,'shutdown/observer')
    shape=list(c.geometry(text,mode,ram=140))
    first=re.findall(r'BH19 layer=(\d+) card=(\d) seq=(\d+) T=(\d+) pf=0 .*?nonfinite=(\d+) inactive_nonzero=(\d+)',text)
    need(len(first)==text.count('BH19 layer=')==2 and {x[1] for x in first}=={'0','1'} and all(int(l)<40 and int(l)%2==int(card) and seq==t=='1' and bad==inactive=='0' for l,card,seq,t,bad,inactive in first),'cold decode not established')
    counts=re.findall(r'BH card=(\d) prefill=(\d) calls=(\d+) pairs=(\d+)',text)
    need(len(counts)==4 and {(a,b) for a,b,*_ in counts}=={('0','0'),('1','0'),('0','1'),('1','1')},'physical coverage')
    need(all((int(p)>=int(n)>0 if f=='0' else n==p=='0') for _,f,n,p in counts),'unexpected prefill')
    exp,=re.findall(r'BH exposure hot=1 decode=(\d+)/(\d+) prefill=(\d+)/(\d+) cutoff=(\d+)',text)
    dc,nd,pf,nf,cut=map(int,exp)
    need(0<dc<nd and nd%240==0 and dc==sum(int(row[3]) for row in counts) and pf==0 and nf==cut,'route accounting')
    logical=re.findall(r'BH logical slot=(\d) decode=(\d+) prefill=(\d+)',text)
    need(sorted(logical)==sorted((card,p,'0') for card,f,_,p in counts if f=='0'),'per-card accounting')
    chunks=[tuple(map(int,row)) for row in re.findall(r'prefill chunk of (\d+) tokens, (\d+) of them to layer (\d+):',text)]
    need(len(chunks)==text.count('prefill chunk of '),'unparsed chunk')
    if label=='long':need(chunks==[(4398,1730,20)]+[(8192,8192,20)]*3+[(5147,2479,20)] and nf==4734840,'wrong bypass geometry')
    else:need(label=='hi' and not chunks and nf==0,'expected step prompt')
    return dict(first=first,shape=shape,exposure=[dc,nd,pf,nf,cut],chunks=chunks)

def setup(label):
    h.private(stage);need(label in LABELS and sha(Path(svc.__file__))==SERVICE,'scope/launcher')
    need(sha(here/'matched18.py')=='4d12f420e399dde1b5a7cd9238355588789f5973b4da8d943ef2537fcba8c008','supervisor')
    need(sha(stage/'workload.py')==sha(here/'request19.py')==CLIENT and sha(stage/'requests.json')==PLAN,'requests')
    m=h.setup('long',replay=True);m.audit_gate()
    m.task,m.root,m.unit,m.__file__='T440',stage/label,'p150-diagnostic440.service',str(Path(__file__).resolve())
    m.permit,m.authorize,m.candidate=permit,authorize,candidate
    m.schedule=[(c.DUAL,label)];m.ref='T440';m.pin=PLAN;m.plan=json.loads((stage/'requests.json').read_bytes())
    m.A.client.payload=payload;m.details=lambda text,mode:details(text,mode,label)
    r=m.plan['rows'][label];need(m.w.sha(m.w.blob(payload(r)))==r['request_sha'],'payload')
    return m

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--check']:
        for name in LABELS:
            m=setup(name);exe,pack,check=candidate(c.DUAL);check();m.A.g.config.ENGINE=exe
            argv=m.A.argv_for(m.root/'0',pack);need(argv[0]==str(exe) and argv[argv.index('--max-context')+1]=='262144','args')
            print('OFFLINE',name,m.plan['rows'][name]['prompt_n'],m.schedule,ELF)
    else:
        label,action=sys.argv[1:];need(action in ('inside','launch'),'action');authorize(label);m=setup(label);candidate(c.DUAL)[2]()
        if action=='inside':m.inside()
        else:
            need(permit(label)-time.time()>(420 if label=='long' else 240) and not m.root.exists(),'window or repeated root')
            svc.health(c.DUAL,pre=True);svc.check_port(svc.PORT);h.headroom('ADMIT',80);m.launch(label)
