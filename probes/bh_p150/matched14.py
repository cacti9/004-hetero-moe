"""T418 reuses T416's live supervisor and frozen streams, with a distinct ELF/bank/permit."""
import importlib.util,json,os,sys,types
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import matched13 as prev, table13 as replay
from matched13 import dual,sha,stamp,need,svc,mx,base,DEST
from install_p150 import tree,MANIFEST,DUAL_MANIFEST,FAST_COMMIT
stage=base/'T418'; bank=base/'T417/mxfp4_hot';manifest=base/'T417/manifest.json'
CANDIDATE='974c552b88f52cfdc24bb9f37d17b2984e9a036229fe86a616bc9fed00da8006'
BANK_RECEIPT='7594ad6d6b5c96495c7ee7857bd3481195287fee2691c9f2558489dc6047b10a'
SEAL='231a1c5c56decbad57e40a917ec3c2dbe9f478f275049cd535833ab2a88062f0'
AUDIT='f86a8de2b0e08a9e216b283a156cfcd2631bcf019eae7e1b1e3d0b53088c0f26'
SPEED='dee48ef8c665f50277a5682bd62b662d3ccd5ea26c3f4b22f3618a0d0cdbd958'
LONG='979cd0dfaed38a006b926624d5276d5b75476f8e639ab6485e6ccb938934ed99'
PRIOR={'audit':prev.AUDIT,'speed':'32cb846a646c526caf978566424e00cc3e8efb76bc7af8070efbd13934bb0853','long':'f33bef030af7afa260209b6cb664038157660b269b6e14314e837d286c3de5df'}
ORIGINAL='9f40b42fa4cb85fc731e62b35335b7f2b71a948e75345e4c8e589017650f4c48'
service=Path(svc.__file__)

def prepared():
    need(sha(here/'matched13.py')=='6c3da6516ffc693dee0a30d41cfb7dd801abe5c631415155c7cca4a7594a3e53' and
         sha(here/'table13.py')=='efaaaef641456f6887ff4e1509b3f2a10367fe0eca519af57881ffa97bcd60a5','supervisor drift')
    need(sha(service.parent/'p150_geometry13.py')=='1798098ea23eaca56a88174d802241e3ae870ecb97608b79838196a14901f3ec','geometry drift')
    for label,digest in PRIOR.items():need(sha(prev.stage/label/'complete.json')==digest,'prior result')

def records():
    need(BANK_RECEIPT and sha(manifest)==BANK_RECEIPT,'bank receipt')
    receipt=json.loads(manifest.read_bytes());need(receipt['rank']==[17,91] and receipt['bytes']==59719680000 and receipt['overlap']==1480 and receipt['source']==mx.RECEIPT,'conversion')
    need(set(bank.iterdir())=={bank/'ids.bin',bank/'bank.bin'},'bank tree')
    return receipt

def seal():
    receipt=records();stats={}
    for name in ['ids','bank']:
        p=bank/(name+'.bin');stats[name+'.bin']=stamp(p)
        need(stats[name+'.bin'][2]==(12000 if name=='ids' else 59719680000) and sha(p)==receipt[name] and stamp(p)==stats[name+'.bin'],'bank readback')
    path=stage/'bank.json'
    with path.open('x') as f:json.dump(dict(source=BANK_RECEIPT,files=stats),f,sort_keys=True);f.flush();os.fsync(f.fileno())
    print('PASS seal',sha(path))

def candidate(mode):
    need(mode==dual and sha(service)==ORIGINAL,'mode or launcher drift')
    records();path=stage/'bank.json';need(SEAL and sha(path)==SEAL,'bank seal')
    detail=json.loads(path.read_bytes());need(detail['source']==BANK_RECEIPT,'wrong manifest')
    watched=mx.watch_parts(base/'T410/receipt.json',svc.HOME_FS)
    need(sha(DEST/'pins.json')==MANIFEST and sha(DEST/'dual-pins.json')==DUAL_MANIFEST and (DEST/'fast-pins.json').read_bytes()==FAST_COMMIT,'deployment')
    data=json.loads((DEST/'pins.json').read_bytes());runtime=stage/dual;exe=runtime/'bin/basalt'
    need(tree(runtime)=={**data['trees']['speed'],'bin/basalt':CANDIDATE} and tree(DEST/'venv')==data['trees']['venv'] and sha(Path('/usr/bin/python3'))==data['python'],'runtime drift')
    for name in ['ids.bin','bank.bin']:
        p=bank/name;watched[p]=stamp(p)
        need(watched[p]==detail['files'][name] and svc.command('findmnt','-nro','UUID','-T',str(p))==svc.RESOURCE_FS,'bank drift')
    for p in [exe,path,manifest,service]:watched[p]=stamp(p)
    def guard():
        need(all(stamp(p)==s for p,s in watched.items()),'candidate drift')
    guard();return exe,mx.PARTS[0],guard

def setup(label):
    m=h.setup(label)
    def bank_path(mode):
        need(mode==dual,'dual only');return bank
    m.svc=types.SimpleNamespace(**vars(svc));m.svc.bank_path=bank_path
    return m

# Independent module namespace keeps historical replay pointed at T416.
prepared()
spec=importlib.util.spec_from_file_location('private418',here/'matched13.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
h.__file__=__file__;h.CANDIDATE=CANDIDATE;h.stage=stage;h.EXE=stage/dual/'bin/basalt';h.TASK='T418';h.HOT_START=17;h.AUDIT=AUDIT;h.candidate=candidate
protocol=types.SimpleNamespace(**vars(h));protocol.setup=setup

def compare(label):
    runs=replay.verify(label,protocol)
    if label=='audit':return
    old=replay.verify(label)
    need([r['shape'] for r in old]==[r['shape'] for r in runs],'different placement')
    print('Historical T416 → T418, same T389 and context',label)
    for a,b in zip(old,runs,strict=True):
        need(a['mode']==b['mode'] and list(a['rows'])==list(b['rows']),'order')
        print(a['mode'],replay.t.speed(a),replay.t.speed(b))
    for k in replay.t.speed(old[0]):
        f=replay.st.harmonic_mean if k=='warm' else replay.st.mean
        a,b=[f(replay.t.speed(r)[k] for r in group) for group in (old,runs)]
        print(k,round(a,5),round(b,5),'change %',round(100*(b/a-1),4))

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['seal']:seal()
    elif sys.argv[1:]==['--check']:
        candidate(dual)[2]()
        for label in h.LABELS:
            h.check(label);m=setup(label);need(m.svc.bank_path(dual)==bank and m.task=='T418' and Path(m.__file__).samefile(__file__),'supervisor path')
    else:
        label,action=sys.argv[1:];need(label in h.LABELS,'label')
        if action=='replay':compare(label)
        else:
            need(action in ('launch','inside'),'action');h.authorize(label);m=setup(label);m.audit_gate();candidate(dual)[2]()
            if action=='launch':m.launch(label)
            else:m.inside()
