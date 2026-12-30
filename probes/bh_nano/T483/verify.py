# Independent readback: no C++ pack, unpack or gate imports.
from pathlib import Path
import struct,os,json,hashlib,subprocess
import numpy as np
root=Path.home()/'p150-nano-bank'
src=Path('/home/thebe/ResourceVol/basalt-daily/models/Mistral-5-Nano-Preview-MXFP4.basalt')
state=src.stat()
assert state.st_size==59214119810
assert 'ordinal 27 bytes 25367150592' in Path('build.log').read_text()
checks=Path('banks.sha256').read_text()
assert [l.split()[1] for l in checks.splitlines()]==['A.bin','B.bin']
for f in ('A.bin','B.bin'):assert (root/f).stat().st_size==7168*8*442368
subprocess.run(['sha256sum','--check','-'],input=checks,text=True,cwd=root,check=True)
print('hashing source')
f=src.open('rb'); sha=hashlib.sha256(); entries={}; header=f.read(64+128*8)
for i in range(8):
    key,off,n,h=struct.unpack_from('<64sQQ32s',header,64+i*128)
    entries[key.rstrip(b'\0').decode()]={'offset':off,'bytes':n,'sha256':h.hex()}
f.seek(0)
for key,ent in entries.items():
    sha.update(f.read(ent['offset']-f.tell())); sub=hashlib.sha256(); left=ent['bytes']
    while left:
        chunk=f.read(min(8<<20,left));assert chunk
        left-=len(chunk);sub.update(chunk);sha.update(chunk)
    assert sub.hexdigest()==ent['sha256'],key
assert f.tell()==state.st_size
print('source',sha.hexdigest())
f.seek(entries['meta']['offset']);kv=json.load(f)['gguf_kv']
assert kv['mistral5.layer_pattern'].index('E')==6
assert kv['mistral5.expert_weights_scale']==3.1600000858306885
# Decode independent split-half MX block and re-derive optimal e and codes
# for a column in every chunk of every strip. Channel-local inverse mapping.
def check(m,buf,c,k):
    base=(c//2048)*2048*9; j=c%2048
    e=buf[base+j]; codes=buf[base+min(k,2048)+8*j:base+min(k,2048)+8*j+8]
    b=m[:,c//32,:]; q=(b[:,1+c%16]>>(4*((c//16)%2)))&15
    vals=np.array([0,1,2,3,4,6,8,12])[q&7]*np.where(q<8,1,-1)*np.exp2(b[:,0].astype(int)-128)
    if not vals.any(): assert not e and not any(codes);return
    e0=int(np.floor(np.log2(np.max(np.abs(vals)))))+127
    candidates=np.arange(e0-1,e0+2);step=np.exp2(candidates-129)[:,None]
    mag=np.minimum(7,np.floor(np.abs(vals)/step+0.5)).astype(int)
    idx=np.argmin(((np.abs(vals)-mag*step)**2).sum(1)); best=mag[idx];best+=8*((vals<0)&(best!=0))
    assert e==candidates[idx] and bytes((best[::2]+16*best[1::2]).tolist())==codes
count=0
for side,name in enumerate(('A.bin','B.bin')):
    with (root/name).open('rb') as bank:
        for l in range(14):
            ordinal=2*l+side
            for expert in (0,511):
                bank.seek((512*l+expert)*8*442368)
                f.seek(entries['experts']['offset']+(ordinal*512+expert)*3342336)
                raw=np.frombuffer(f.read(3342336),np.uint8).reshape(2,-1)
                for ch in range(8):
                    for half,k,num in ((0,768,32),(1,4096,6)):
                        for s in range(num):
                            if half: idx=ch+8*s
                            elif s<6:idx=3*(ch+8*(s//3))+s%3
                            else:idx=48+2*(ch+8*((s-6)//2))+(s-6)%2
                            strip=bank.read(9*k); m=raw[half].reshape(-1,16,k//32,17)[idx]
                            for base in range(0,k,2048):
                                c=base+(ordinal*157+expert*19+idx*67)%min(k,2048)
                                check(m,strip,c,k);count+=1
assert src.stat().st_mtime_ns==state.st_mtime_ns
print('independent GSQ column matches',count)
report={'source':{'path':str(src),'name':'Mistral-5-Nano-Preview MXFP4','bytes':state.st_size,'mtime_ns':state.st_mtime_ns,'sha256':sha.hexdigest(),'BASALTMF_version':2,'verified_sections':entries},'format':'native bh_gsq::pack_strip_bfp4 gsq_opt=true; K chunk 2048','slot':'ordinal//2*512+expert, 8 channels of 442368 B: 32 W1 strips K768 then 6 W2 strips K4096. t%8 increasing t. W1 first 16 tiles have 3 strips then 104 tiles 2 each. W2 tiles 0..47 one each.','banks':{name:{'sha256':digest,'bytes':7168*8*442368,'ordinals':list(range(i,28,2))} for i,(digest,name) in enumerate(line.split() for line in checks.splitlines())},'excluded':'MTP ordinal 28','first_routed':'ordinal 0: blk.5.moe, E at index 6','routed_scale':kv['mistral5.expert_weights_scale'],'gate_protocol':Path('freeze.md').read_text(),'gate_result':Path('gate.log').read_text(),'frozen':Path('frozen.sha256').read_text(),'verification':f'full sha256sum --check after write, all source sections rehashed, independently recomputed {count} GSQ columns, experts 0/511 every ordinal every strip chunk'}
(root/'manifest.json').write_text(json.dumps(report,indent=2)+'\n');(root/'SHA256SUMS').write_text(checks)
print(checks)
