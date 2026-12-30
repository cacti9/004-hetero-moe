"""T366 bounded public references, fixed revision and exact ranges only. No engine."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys

LAB=Path(__file__).resolve().parents[2]
S=LAB/'.scratch'; OUT=S/'T366/reference'
REV='1589ebaad349c28fa53ee02584ff0b48c1728522'
SOURCES=[(47,1,384006168,'d2f2b00b1913d0c508acee1c04051c648ce9dcf4e0328702fc5f0ed4d14dc7bf'),
         (48,14,384016682,'56f2a0e34e77d02ced3a9a25569283b1836dd0480faeb5c26811d9fdb70e9ead')]
BLOCK=64<<20


def check(x,label):
    if not x: raise ValueError(label)


def sha(b): return hashlib.sha256(b).hexdigest()


def pinned(name,digest):
    raw=(LAB/name).read_bytes(); check(sha(raw)==digest,'pin '+name); return raw


def run(fetch=False):
    pinned('probes/iq_source/get_fixture.py','4c5481c87db16a1f40b71c0816bf94da4f4dffe0c459a07ff0f9703c68b6af2d')
    sys.path.insert(0,str(LAB/'probes/iq_source'))
    import get_fixture as hf
    model=json.loads(pinned('.scratch/T126/api2.json','2d5c97f24d1d315166e938afb1b2031ee43e0a2a7883c7fb8e58259ac6b99193'))
    config=pinned('.scratch/T126/official-config.json','8be45ce0476004a3f529fd896115a4a2e800a129ad2d3ec05b16050f52e21879')
    index=json.loads(pinned('.scratch/T126/official-model.safetensors.index.json','defec104573adef334cdd62afa003f4b939dbfdd5b027c1b429b040a6972e05e'))['weight_map']
    meta=json.loads(pinned('.scratch/T014/meta.json','74ccb124f701d5a7f4e1e8974c04def8c8decaa637c20e067a00e9af957484d2'))
    check(meta['checkpoint']['config_sha256']==sha(config) and REV==model['sha']==hf.REV and model['id']=='deepseek-ai/DeepSeek-V4.1-Flash-1214','official identity')
    if fetch: OUT.mkdir(mode=0o700)
    check(OUT.resolve()==OUT and OUT.stat().st_mode&0o777==0o700,'private directory')
    ledger=[]; used=0; references=[]
    for shard,layer,n,digest in SOURCES:
        name=f'model-{shard:05}-of-00048.safetensors'
        hub,=[v for v in model['siblings'] if v['rfilename']==name]; total=hub['size']
        origin,=[v for v in meta['sources'] if v['path']==name]
        check(total==origin['size'] and hub['lfs']['sha256']==digest,'source geometry')
        hf.URL=f'https://huggingface.co/{model["id"]}/resolve/{REV}/{name}'
        hf.SHA=digest; hf.TOTAL=total
        def get(label,start,size):
            nonlocal used
            used+=size
            check(used<=257*2**20 and 0<=start<start+size<=total,'reference budget')
            path=OUT/f'{shard}-{label}'
            if fetch:
                with path.open('xb') as f:
                    hf.stream(start,size,f,hashlib.sha256()); f.flush(); os.fsync(f.fileno())
            check(path.resolve()==path and path.stat().st_size==size,'extent')
            raw=path.read_bytes()
            ledger.append([name,label,start,size,sha(raw)])
            return raw
        first=get('first',0,BLOCK); last=get('last',total-BLOCK,BLOCK)
        h=hashlib.sha256(first); h.update(last); h.update(struct.pack('<Q',total))
        check(h.hexdigest()==origin['fingerprint_sha256_first_last_64mib_and_size'],'declared fingerprint mismatch')
        base=8+struct.unpack_from('<Q',first)[0]; check(8<base<BLOCK,'header size')
        items=json.loads(first[8:base],object_pairs_hook=hf.unique); items.pop('__metadata__',None)
        check(set(items)=={k for k,v in index.items() if v==name},'index')
        end=0
        for lo,hi in sorted(v['data_offsets'] for v in items.values()):
            check(end==lo<hi,'shard layout');end=hi
        check(base+end==total,'shard extent')
        for j,row in enumerate([0,n//2,n-32]):
            entry=dict(layer=layer,row=row)
            for field,dtype,width in [('weight','F8_E4M3',256),('scale','F8_E8M0',8)]:
                t=items[f'layers.{layer}.engram.embed.{field}']; x,y=t['data_offsets']
                check(t['dtype']==dtype and t['shape']==[n,width] and y-x==n*width,'official layout')
                loc=base+x+row*width; size=32*width
                if loc+size<=BLOCK: raw=first[loc:loc+size]
                elif loc>=total-BLOCK: raw=last[loc-(total-BLOCK):loc-(total-BLOCK)+size]
                else: raw=get(f'{j}-{field}',loc,size)
                check(len(raw)==size,'rows'); entry[field]=raw
            references.append(entry)
        print('verified public shard endpoints and row extents',shard,h.hexdigest(),flush=True)
    evidence=dict(revision=REV,ranges=ledger,bytes=used)
    if fetch:
        with (OUT/'ledger.json').open('x') as f: json.dump(evidence,f)
    check(json.loads((OUT/'ledger.json').read_bytes())==evidence,'ledger')
    print('reference bytes',used,'ledger',sha((OUT/'ledger.json').read_bytes()))
    return references


if __name__=='__main__':
    os.umask(0o077)
    check(sys.argv[1:] in ([],['--reference-ranges']),'explicit flag')
    run(bool(sys.argv[1:]))
