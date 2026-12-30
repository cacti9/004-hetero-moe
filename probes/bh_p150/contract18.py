"""Offline T434 candidate contract. Not registered in the live launcher."""
import json,re,sys,os,stat
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import screen18 as s
from screen18 import need,sha,stamp,DEST
from install_p150 import tree,MANIFEST,DUAL_MANIFEST,DUAL_RECEIPT
DUAL='stq225-dual';SOLO='stq225-stock';ALIAS='deepseek-v4.1-flash-1214-stq-2.25bpw'
CANDIDATE='1e4b2e1117452e6dcd8e62c6d4be2320983b78a20854364f0d04126507065aa0'
PINS={DUAL:CANDIDATE,SOLO:s.stock};BANK=DEST/'T400/dual_hot'
BUILD='846dab790fdf6a4e1dd0980e2c696f6d6e41b0f379ba974fb3184e844b7f28f8'
RUNTIME={DUAL:s.base/'T434'/DUAL,SOLO:DEST/SOLO}
RECEIPT='67853dc4cb36056ff67367fcad29712098cd8ab7f8b3150450182e3636710ae5'  # T430 readback, independently checked by T435

def options(mode,context):
    need(mode in PINS and context in (8192,262144),'mode/context')
    return ['--max-context',str(context),'--vision','dynamic','--ple-io','direct','--kv','fp8','--ram-reserve-mib','8192','--vram-reserve-mib','2304','--resident-budget-gib','59.50','--diag-tier-ram','140','--diag-tier-vram','54']

def artifacts(mode,*,offline=False):
    need(mode in PINS,'mode');exe=RUNTIME[mode]/'bin/basalt';watched={exe:stamp(exe)}
    data=json.loads(s.pinned(DEST/'pins.json',MANIFEST));need(tree(RUNTIME[mode])=={**data['trees']['speed'],'bin/basalt':PINS[mode]},'runtime')
    if mode==DUAL:
        build=json.loads(s.pinned(s.base/'T434/build.json',BUILD));need(build['dual']==CANDIDATE and all(sha(Path(p))==pin for p,pin in build['inputs'].items()),'build drift')
        seal=json.loads(s.pinned(DEST/'dual-pins.json',DUAL_MANIFEST));need(seal['source']==DUAL_RECEIPT,'T400')
        for name in ('ids.bin','bank.bin'):
            path=BANK/name;watched[path]=stamp(path);need(watched[path][1:]==seal['files']['T400/dual_hot/'+name][1:],'bank drift')
    if not offline:
        need(RECEIPT is not None,'18B not sealed')
        from fetch18 import mount,directory,receipt
        mount();directory(s.root);need(set(s.root.iterdir())=={s.dest},'pack directory')
        proof=json.loads(s.pinned(receipt,RECEIPT));watched[receipt]=stamp(receipt);watched[s.dest]=stamp(s.dest)
        need((proof['repo'],proof['rev'],proof['uuid'])==(s.repo,s.rev,s.RESOURCE_FS) and proof['free']>=90*s.G,'pack provenance')
        need(proof['files']==[dict(name=s.name,sha256=s.expected,stamp=watched[s.dest])] and watched[s.dest][2]==s.size and stat.S_IMODE(s.dest.stat().st_mode)==0o600,'pack identity')
    def check():
        for p,v in watched.items():need(stamp(p)==v,'changed '+str(p))
    check();return exe,s.dest,check

def geometry(text,mode,*,audit=False,startup=False,ram=141):
    need(mode in PINS and (mode==DUAL or not audit),'mode')
    def rows(pattern):return [tuple(map(int,x)) for x in re.findall(pattern,text)]
    (p,r,f,b),=rows(r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies (\d+)')
    need(0<p<55 and r==ram and ram in (140,141) and p+r+f==384 and b==0,'resident tiers')
    ext=rows(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)')
    need(ext and all(m==p and p<slots<=54 for slots,m in ext),'extension cap');n=ext[0][0]
    seeds=rows(r'VRAM expert tier seed: (\d+) of (\d+) copy slots filled from the (\d+) experts a layer held in RAM')
    need(seeds and seeds[0]==(40*(n-p),40*(n-p),r),'incomplete seed')
    if mode==SOLO:
        need('BH ' not in text and 'GRID id=' not in text,'unexpected stock peer');return p,n,r
    need(text.count('BH loaded width=75 bytes=59719680000 ')==1 and sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ',text))==['0','1'],'dual writers')
    allocated={140:63669534720,141:64172851200}[ram]
    need(text.count(f'BH STQ v8 RAM allocated={allocated} homes={ram} spare=1 per layer')==1 and text.count(f'BH STQ v8 primary={p} copy_plan={n-p} cap=54\n')==1,'STQ plan')
    need(text.count('BH homes L=')==text.count('BH parity L=')==text.count('BH seed L=')==40,'layer counts')
    actual=rows(r'BH seed L=(\d+) primary=(\d+) copies=(\d+) filled=(\d+) slots=(\d+) bytes=(\d+) capacity=(\d+) conflicts=0\n')
    need(len(actual)==40,'seed audit')
    for l in range(40):
        need(text.count(f'BH parity L={l} slot={l%2} first={75*(l//2)} count=75\n')==1 and text.count(f'BH homes L={l} primary={p} ram={r} file={f-75} card=75 RAM_ranks={p}:54,130:{p+r+74}\n')==1,'hot hole')
        layer,a,b,filled,count,used,capacity=actual[l]
        need((layer,a,b,filled,count)==(l,p,n-p,n,n) and 8523264*n<=used<=capacity<=11288064*n,'seed widths')
    occ=rows(r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)')
    need(len(occ)==text.count('BH occupancy'),'occupancy syntax')
    if audit:
        need(occ and occ[0]==(0,40*n,40*n,3000,0) and (startup or any(t>0 for t,*_ in occ)) and all(40*p<=used<=slots<=54*40 and hot==3000 and not bad for _,used,slots,hot,bad in occ),'occupancy')
    else:need(not occ and 'BH EXACT' not in text,'diagnostics')
    return p,n,r
