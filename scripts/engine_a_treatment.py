"""Only the verified T366 table is eligible; no alternate packs or settings."""
import hashlib
import json
import os
from pathlib import Path
import struct

LAB=Path(__file__).resolve().parents[1]
S=LAB/'.scratch'
ROOT=S/'T366'
PATH=ROOT/'artifact/ISTA-1214-IQ1_M-Engram-Q6_K.basalt'
WHOLE='80bb7470e521aafe393802df794b089ab95d271d3837e63ee74437bfb413b860'
RECEIPT='3e66420f8a9123d6a034f93edd1b0c4644038229fc8e44f68d9964d59f6218e2'
ARMS={364:'A',365:'AA',366:'B',367:'ABBA'}


def need(ok,why):
    if not ok: raise ValueError(why)


def sha(raw): return hashlib.sha256(raw).hexdigest()


def pinned(path,pin):
    raw=path.read_bytes(); need(sha(raw)==pin,'changed '+path.name); return raw


def identity():
    r=json.loads(pinned(ROOT/'candidate-build.json',RECEIPT))
    st=PATH.lstat()
    need(PATH.resolve()==PATH and all(getattr(st,'st_'+k)==v for k,v in r['artifact'].items()),'artifact identity')
    return r


def entries(raw):
    result={}; count=struct.unpack_from('<I',raw,12)[0]
    for i in range(count):
        key,at,n,h,part=struct.unpack_from('<64sQQ32sB',raw,64+128*i)
        key=key.rstrip(b'\0').decode(); need(not part and key not in result,'section identity')
        result[key]=(at,n,h.hex())
    return result


def verify():
    r=identity()
    need(r['sha256']==WHOLE and r['status']=='verified_stage','stage receipt')
    manifest=pinned(ROOT/'build-exit0','b50d136d7d9c59cf767f3bb02271b2b24a37db68a42e3886516272f4a2c05eeb')
    for line in manifest.decode().splitlines():
        pin,name=line.split('  '); pinned(LAB/name,pin)
    prior=json.loads(pinned(S/'T365/live/complete.json','59f2723b1bf286d1336f79b44ff005eb5328ae75d3dc23fe8ce749ea093bedc6'))
    need(prior['summary']['repeat_pass'] and prior['acceptance']['service_exit']==0,'T365 gate')
    old=entries(pinned(S/'T049/header','07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a'))
    donor=entries(pinned(S/'T014/header-01.bin','5d5a8d2e589445617e65b107bf990362279d5ad055d6ad976b6ed58497d3eebb'))
    fd=os.open(PATH,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        head=os.pread(fd,65536,0); need(sha(head)==r['header'],'candidate header')
        new=entries(head); need(list(old)==list(new) and len(new)==14,'section count')
        for k in old:
            if k=='engram': need(new[k][1:]==donor[k][1:],'Q6_K payload')
            elif k!='meta': need(new[k][1:]==old[k][1:],'altered payload')
        at,n,h=new['meta']; raw=os.pread(fd,n,at); need(sha(raw)==h==r['meta'],'meta')
        a=json.loads(pinned(S/'T049/meta',old['meta'][2])); b=json.loads(raw)
        need(b.pop('engram_overlay')['section_sha256']==new['engram'][2] and b['name']==PATH.stem,'provenance')
        a['name']=b['name']
        a['engram'].update(type='Q6_K',type_id=14,row_bytes=210,bytes=161284798500)
        a['tensors']['per_layer_token_embd.weight'].update(type='Q6_K',type_id=14,bytes=161284798500)
        need(a==b and os.path.samestat(PATH.lstat(),os.fstat(fd)),'Engram only')
    finally: os.close(fd)
    identity()


def judge(starts,grade):
    need(len(starts)==4,'four paired starts')
    left=[starts[0],starts[3]]; right=[starts[1],starts[2]]
    def scores(side): return [s['scores'] for s in side]
    def timing(side): return [s['rows'] for s in side]
    result=grade.compare(scores(left),scores(right),timing(left),timing(right))
    repeat=grade.stable(scores(left),timing(left))['repeat_pass']
    def slots(s):
        return [(x['after'],x['primary'],x['slots']) for x in s['log']['attachments']]
    geometry=all(slots(a)==slots(b) and a['log']['tier']==b['log']['tier'] for a,b in zip(left,right))
    def pss(s,k): return s['service']['snapshots'][k]['pss']
    growth={k:sum(pss(b,k)-pss(a,k) for a,b in zip(left,right))/(2*2**30) for k in ('S2','last')}
    memory=max(growth.values())<=1
    loss=grade.contrast(scores(right),scores(left))['quality_pass']
    decision='inconclusive'
    if repeat and geometry:
        if result['metrics_pass'] and memory: decision='adopt'
        elif loss or not (memory and result['speed_pass'] and result['latency_pass']): decision='reject'
    return dict(result,repeat_pass=repeat,paired_placement=geometry,pss_delta_gib=growth,memory_pass=memory,clear_loss=loss,decision=decision)
