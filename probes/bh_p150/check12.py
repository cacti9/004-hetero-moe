#!/usr/bin/env python3
"""T413 offline CPU audit. Wait for acquisition exit before touching published packs."""
import hashlib, json, os, select, stat, struct, sys, traceback
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]; S=ROOT/'.scratch'; OUT=S/'T413'
REPO='jesdga/DeepSeek-V4.1-Flash-1214-Basalt'; REV='1e350a449593b6c9b260ddd514fce81d7bfa714a'
NAMES=[f'DeepSeek-V4.1-Flash-1214-0{i}.basalt' for i in (1,2)]
SIZES=[288792511757,221954725700]
SHA=['8e4eff92411240ae426dbc2a4712b610317f6a013017bd6c6290af20fef9ad5c','4ec246e59ccaec4e13e7825b71a477fcd34aeac5be2af86850e11d5b912b82e9']
PLAN=['09fa7ab7e89a27149be697a647c68a5a195d19e8eb56cb40ea1fb92fa79fc12a','0660254d96747e5a573080c913b48e8306bd21b5d858c10085b153d41f0c64b5']
H=['c732c53da8cdd462797a76aa17bc0a1278855b2864cb9c27413d2caad4c06ac4','402da19e87afb4feb5ea0580ebc285da3af87fde80b2ab04b79809c3740801a5']
reads=0

def need(x,msg):
    if not x: raise RuntimeError(msg)
def digest(b): return hashlib.sha256(b).hexdigest()
def pinned(path, expected):
    b=path.read_bytes(); need(digest(b)==expected, 'pin '+str(path)); return b
def read(fd,n,o):
    global reads
    reads+=n; need(reads<2**30,'read budget exceeded'); b=os.pread(fd,n,o); need(len(b)==n,'short read'); return b
def stamp(p):
    st=p.lstat(); need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1 and p.resolve()==p and not st.st_mode&0o022,'unsafe published file')
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]
def audit():
    repo=json.loads(pinned(S/'T409/jesdga.repo','6a3efc518f3b731392fee1bd7e5f17bd72cf84ed3bc76e32bcfd92af6e05bb78'))
    need((repo['id'],repo['sha'])==(REPO,REV),'repo revision')
    for i,n in enumerate(NAMES):
        a,=[x for x in repo['siblings'] if x['rfilename']==n]
        need((a['size'],a['lfs']['size'],a['lfs']['sha256'])==(SIZES[i],SIZES[i],SHA[i]),'LFS pin')
    receipt_bytes=(S/'T410/receipt.json').read_bytes(); receipt=json.loads(receipt_bytes); receipt_sha=digest(receipt_bytes)
    need((receipt['repo'],receipt['rev'])==(REPO,REV) and len(receipt['files'])==2,'receipt identity')
    log=(S/'T410/download.log').read_text().splitlines()
    need(log and log[-1]=='PASS T410 '+receipt_sha,'receipt log digest')
    need([x for x in log if x.startswith(('readback ','SHA256 PASS '))]==[x for i,h in enumerate(SHA,1) for x in (f'readback {i}',f'SHA256 PASS {i} {h}')],'missing or out-of-order readback PASS')
    paths=[Path.home()/'p150-mxfp4'/n for n in NAMES]; stamps=[]; headers=[]
    for i,p in enumerate(paths):
        r=receipt['files'][i]; st=stamp(p); stamps.append(st)
        need(r['name']==NAMES[i] and r['sha256']==SHA[i] and r['stamp']==st and st[2]==SIZES[i] and stat.S_IMODE(p.stat().st_mode)==0o600,'published stamp/receipt')
        h=pinned(S/f'T409/h{i+1}',H[i]); headers.append(h)
        with p.open('rb') as f: need(read(f.fileno(),len(h),0)==h,'published header')
        need(struct.unpack_from('<8sIIQBB',h)==(b'BASALTMF',3,(12,5)[i],SIZES[i],i,1),'header identity')
    rows=[struct.unpack_from('<64sQQ32sB',headers[0],64+128*k) for k in range(12)]
    second=[struct.unpack_from('<64sQQ32sB',headers[1],64+128*k) for k in range(5)]
    need([r for r in rows if r[4]==1]==second,'part table')
    ident=hashlib.sha256()
    for k,o,n,d,i in rows: ident.update(k.rstrip(b'\0')+b'\0'+struct.pack('<BQQ',i,o,n)+d)
    need(headers[0][32:64]==headers[1][32:64]==ident.digest(),'table digest')
    expert,=[r for r in rows if r[0].rstrip(b'\0')==b'experts']; _,base,length,_,part=expert
    need(part==0 and length==40*384*18800640,'experts span')
    coverage=[]
    with paths[0].open('rb') as native:
      _,o,n,d,i,=next(r for r in rows if r[0].rstrip(b'\0')==b'experts.layout')
      layout=read(native.fileno(),n,o); need(i==0 and digest(layout)==d.hex(),'layout identity')
      need([list(map(int,line.split())) for line in layout.splitlines()[1:]]==[[l,39,39,l*384*18800640,18800640] for l in range(40)],'layout entries')
      for ti,t in enumerate((384,400)):
        folder=S/f'T{t}'; plan=json.loads(pinned(folder/'plan.json',PLAN[ti])); need(plan['rev']=='1589ebaad349c28fa53ee02584ff0b48c1728522','official rev')
        keys=plan['keys']; chosen=[]
        for layer in (0,19,20,39):
            idx=next(i for i,k in enumerate(keys) if k[0]==layer); chosen.append((idx,*keys[idx]))
        selected={i for i,_,_ in chosen}; needed=[]
        for shard,start,n,parts in plan['jobs']:
            if any(pos//18800640 in selected for pos,_ in parts): needed.append((shard,start,n,parts))
        ledger=[json.loads(x) for x in (folder/'ranges.jsonl').read_text().splitlines()]
        saved={tuple(x['saved']):x['sha'] for x in ledger if 'saved' in x}; received={tuple(x['received']):x['sha'] for x in ledger if 'received' in x}
        with (folder/'source.bin').open('rb') as source:
          need(os.fstat(source.fileno()).st_size==28200960000,'source length')
          for shard,start,n,parts in needed:
            data=b''.join(read(source.fileno(),sz,pos) for pos,sz in parts); key=(shard,start,n)
            need(len(data)==n and digest(data)==saved.get(key),'source ledger mismatch')
            if shard==3:
                with (S/'T197/model-00003-of-00048.safetensors').open('rb') as orig: need(data==read(orig.fileno(),n,start),'local official mismatch')
            else: need(received.get(key)==saved[key],'official transfer ledger mismatch')
          for idx,layer,expert_id in chosen:
            src=read(source.fileno(),18800640,idx*18800640)
            dst=read(native.fileno(),18800640,base+(layer*384+expert_id)*18800640)
            # GGML MXFP4 blocks: E8M0 then 16 bytes; each byte pairs code j with j+16.
            for m,label in enumerate(('gate/w1','up/w3','down/w2')):
                off=m*6266880; codes=np.frombuffer(src,dtype=np.uint8,count=5898240,offset=off).reshape(-1,16)
                scales=np.frombuffer(src,dtype=np.uint8,count=368640,offset=off+5898240)
                blocks=np.frombuffer(dst,dtype=np.uint8,count=6266880,offset=off).reshape(-1,17)
                need(np.array_equal(scales,blocks[:,0]),f'{t} {layer} {expert_id} {label} E8M0')
                official=np.empty((codes.shape[0],32),dtype=np.uint8); official[:,0::2]=codes&15; official[:,1::2]=codes>>4
                got=np.empty_like(official); got[:,:16]=blocks[:,1:]&15; got[:,16:]=blocks[:,1:]>>4
                need(np.array_equal(official,got),f'{t} {layer} {expert_id} {label} E2M1')
                coverage.append(dict(source=t,layer=layer,expert=expert_id,matrix=label,codes=int(official.size),scales=int(scales.size)))
    need(all(stamp(p)==st for p,st in zip(paths,stamps)),'published file changed')
    return dict(status='PASS',receipt_sha256=receipt_sha,repo=REPO,revision=REV,files=[dict(name=NAMES[i],sha256=SHA[i],stamp=stamps[i]) for i in range(2)],coverage=coverage,read_bytes=reads,source_ledger='sample-intersecting jobs verified against saved and received hashes; shard 3 compared to local original')

def main():
    OUT.mkdir(mode=0o700,exist_ok=True)
    result=None
    try:
        pid=int(sys.argv[1]); fd=os.pidfd_open(pid); print('waiting on pidfd',pid,flush=True)
        poll=select.poll(); poll.register(fd,select.POLLIN); events=poll.poll(5*60*60*1000); os.close(fd)
        need(events,'acquisition exit timeout'); print('acquisition exited; validating',flush=True)
        result=audit()
    except Exception as e:
        traceback.print_exc(); result=dict(status='BLOCKED_OR_FAILED',error=repr(e),read_bytes=reads)
    (OUT/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if result['status']=='PASS' else 1
if __name__=='__main__': sys.exit(main())
