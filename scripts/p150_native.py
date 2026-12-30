"""Pinned MXFP4 pack and engine checks. Not a launcher; requires verified T410 receipts."""
import json,re,stat,os,subprocess as sp
from install_p150 import HOME,STOCK_SHA,need,sha,stamp

SOLO='mxfp4-stock'
DUAL='mxfp4-dual'
PINS={SOLO:STOCK_SHA,DUAL:'3972120b7c0574155d45370bda1e29277a3748e00b45cdbdf3b7f6ed4ad315d9'}
ROOT=HOME/'p150-mxfp4'
PARTS=tuple(ROOT/f'DeepSeek-V4.1-Flash-1214-0{i}.basalt' for i in (1,2))
SIZE=(288792511757,221954725700)
HASH=('8e4eff92411240ae426dbc2a4712b610317f6a013017bd6c6290af20fef9ad5c','4ec246e59ccaec4e13e7825b71a477fcd34aeac5be2af86850e11d5b912b82e9')
REV='1e350a449593b6c9b260ddd514fce81d7bfa714a'
RECEIPT='6fb00992b74a76027243a1ae41076b0c3d0f13070e7afca7e40f5c55160010b8'
SLOT=752025600
AUDIT='57499dbb119e705b3364b7738043d47a0f18df205cb92ed1806d5a50992e5180'
# §0L authorizes deployment from fixed parity + speed; no quality receipt exists.
BENCH={'speed':'3be490ffe6c46ae2ea730ad7670fee5af045b8af697081969f3352cce2ee8230','quality':'deferred'}
SHAPE=(4,16,72)
FIXED='2797f23281f5b52cecc4415805aecc28417fcae71978e8e077eb2d1d981eafc2'

def commit():
    need(BENCH['quality']=='deferred' and re.fullmatch('[0-9a-f]{64}',BENCH['speed']), 'unexpected native release gate')
    return (json.dumps(dict(engines=PINS,receipt=RECEIPT,audit=AUDIT,fixed=FIXED,bench=BENCH,shape=SHAPE),sort_keys=True)+'\n').encode()

def watch_parts(receipt,home_fs):
    need(RECEIPT and sha(receipt)==RECEIPT,'no approved T410 receipt')
    watched={receipt:stamp(receipt)};r=json.loads(receipt.read_bytes());s=ROOT.lstat()
    need(ROOT.resolve()==ROOT and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700 and set(ROOT.iterdir())==set(PARTS),'MXFP4 directory')
    need(r['repo']=='jesdga/DeepSeek-V4.1-Flash-1214-Basalt' and r['rev']==REV and len(r['files'])==2,'MXFP4 source')
    for p,n,h,row in zip(PARTS,SIZE,HASH,r['files'],strict=True):
        need(sp.check_output(['findmnt','-nro','UUID','-T',str(p)],timeout=8,text=True).strip()==home_fs,'wrong MXFP4 filesystem')
        watched[p]=stamp(p)
        need(watched[p][1:]==row['stamp'][1:] and watched[p][2]==n and row['name']==p.name and row['sha256']==h and stat.S_IMODE(p.stat().st_mode)==0o600,'MXFP4 part identity')
    return watched

def geometry(text,mode):
    need(mode in PINS,'MXFP4 mode')
    matches=re.findall(r'expert homes of 384 per layer: main card (\d+), second card 0, RAM (\d+), file (\d+); main card copies 0',text)
    need(len(matches)==1,'MXFP4 tier')
    main,ram,file=map(int,matches[0]);slots=[tuple(map(int,row)) for row in re.findall(r'VRAM expert tier (\d+) of 384 experts per layer \((\d+) beside the prompt workspaces\)',text)]
    need(2<=main<=8 and 66<=ram<=84 and main+ram+file==384 and slots and all(p==main and main<n<=45 for n,p in slots),'MXFP4 placement bounds')
    n=slots[0][0];copies=40*(n-main)
    need(f'VRAM expert tier seed: {copies} of {copies} copy slots filled from the {ram} experts a layer held in RAM' in text,'MXFP4 seed')
    if mode==SOLO:
        need('GRID id=' not in text and 'BH ' not in text,'peer activity under stock')
    else:
        need(text.count('BH homes L=')==40 and text.count('BH parity L=')==40 and 'BH loaded width=75 bytes=59719680000' in text,'dual bank')
        need(sorted(re.findall(r'BH writer slot=(\d+) stripes=100 ',text))==['0','1'],'bank writers')
        for l in range(40):
            need(text.count(f'BH parity L={l} slot={l%2} first={75*(l//2)} count=75')==1 and
                 text.count(f'BH homes L={l} primary={main} ram={ram} file={file-75} card=75 RAM_ranks={main}:54,130:{main+ram+74}\n')==1,'exclusive homes L'+str(l))
    return main,n,ram
