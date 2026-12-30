"""Phase 12A: verify pinned metadata, profile disjointness, and run T041's planner on sparse header fixtures only."""
import hashlib,struct,json,sys,subprocess as sp,os,fcntl,tempfile,shutil
from pathlib import Path
lab=Path(__file__).resolve().parents[2];base=lab/'.scratch';work=base/'T409'; G=2**30
repo='jesdga/DeepSeek-V4.1-Flash-1214-Basalt';rev='1e350a449593b6c9b260ddd514fce81d7bfa714a'
names=['DeepSeek-V4.1-Flash-1214-0%d.basalt'%i for i in (1,2)]
sizes=[288792511757,221954725700]
sha=['8e4eff92411240ae426dbc2a4712b610317f6a013017bd6c6290af20fef9ad5c','4ec246e59ccaec4e13e7825b71a477fcd34aeac5be2af86850e11d5b912b82e9']
heads=['c732c53da8cdd462797a76aa17bc0a1278855b2864cb9c27413d2caad4c06ac4','402da19e87afb4feb5ea0580ebc285da3af87fde80b2ab04b79809c3740801a5']
profile='4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4'
stock='303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422'
slot=18800640*40
def need(x,msg):
    if not x:raise RuntimeError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def pinned(p,h):
    b=p.read_bytes();need(digest(b)==h,p.name);return b
def screen():
    j=json.loads((work/'jesdga.repo').read_bytes());need((j['id'],j['sha'])==(repo,rev),'revision')
    h=[];rows=[];bounds=[65536]*2
    for i,name in enumerate(names):
        f,=[x for x in j['siblings'] if x['rfilename']==name];need((f['size'],f['lfs']['size'],f['lfs']['sha256'])==(sizes[i],sizes[i],sha[i]),'LFS')
        b=pinned(work/f'h{i+1}',heads[i]);h.append(b);n=(12,5)[i]
        need(struct.unpack_from('<8sIIQBB',b)==(b'BASALTMF',3,n,sizes[i],i,1),'v3')
        rows.append([struct.unpack_from('<64sQQ32sB',b,64+128*k) for k in range(n)])
    need([r for r in rows[0] if r[4]]==rows[1],'part 2')
    s={};ident=hashlib.sha256()
    for key,o,n,d,i in rows[0]:
        key=key.rstrip(b'\x00');ident.update(key+b'\0'+struct.pack('<BQQ',i,o,n)+d);k=key.decode()
        need(k not in s and o%2097152==0 and o>=bounds[i] and n>0,'bounds');s[k]=(i,o,n,d.hex());bounds[i]=o+n
    need(bounds==sizes and h[0][32:64]==h[1][32:64]==ident.digest() and struct.unpack_from('<Q32s',h[0],64+128*12)==(sizes[1],ident.digest()),'identity')
    payload=[(i,0,b) for i,b in enumerate(h)]
    for k in ('meta','experts.layout'):
        i,o,n,d=s[k];b=pinned(work/k,d);need(len(b)==n,k);payload.append((i,o,b))
    i,o,n,d=s['dspark/gguf'];b=pinned(work/'dspark.meta','5e3f5e8efdc4e67f8c32bec053e55eb5c15941c49450dbdcdc2e09b6ad664d87');need(b[:4]==b'GGUF' and i==1 and n==7959266880,'draft');payload.append((i,o,b))
    meta=json.loads((work/'meta').read_bytes());old=json.loads((base/'T049/meta').read_bytes());need(meta['arch']=='deepseek41' and meta['checkpoint']['experts']['format']=='mxfp4' and all(meta['geometry'][k]==v for k,v in old['geometry'].items()),'geometry')
    e=meta['engram'];need(e['type_id']==43 and e['row_bytes']==264 and e['rows']*264==s['engram'][2] and e['row_values']==256 and s['engram'][0]==1 and meta['dspark']['architecture']=='dflash','Engram or DSpark')
    need(s['gguf'][0]==1 and {x['type_id'] for x in meta['tensors'].values()}=={0,30,43,46},'dense')
    layout=(work/'experts.layout').read_text().splitlines();need(len(layout)==41 and layout[0].startswith('# experts v5:') and s['experts'][0]==0 and s['experts'][2]==slot*384,'layout')
    need(5120*2304*3//32*17==slot//40 and (119*G//2)//slot==84,'slot')
    prof=pinned(base/'T041/data/profiles/deepseek41-40x384.prof',profile);ranks=[[] for _ in range(40)]
    for l,x in struct.iter_unpack('<HH',prof[20:20+4*15360]):ranks[l].append(x)
    ids=pinned(base/'T400/dual_hot/ids.bin','64ae1059b4850b9db416cfa8897518a6f61454b0736cffc719918928941e221d')
    for l,r in enumerate(ranks):
        need(list(map(int,layout[l+1].split()))==[l,39,39,l*384*18800640,18800640],'MXFP4')
        need(sorted(r)==list(range(384)) and tuple(r[55:130])==struct.unpack_from('<75I',ids,300*l),'rank map')
    need(32607*2**20//slot==45,'physical bound');print('Verified v3',ident.hexdigest(),'slot',slot,'RAM 84 GPU physical upper 45 < 55; T400 40/40 maps',flush=True)
    return payload

def plan():
    payload=screen();sys.path.insert(0,str(lab/'scripts'));import p150_service as svc
    exe=base/'T041/bin/basalt';need(svc.sha(exe)==stock and shutil.disk_usage(lab).free>63*G,'stock/disk')
    with (svc.DEST.parent/'device.lock').open('a') as f,(base/'T368/device.lock').open('rb') as g,tempfile.TemporaryDirectory(dir=work) as folder:
        for fp in (f,g):fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        svc.health('iq2-stock',pre=True);tmp=Path(folder)
        for i,name in enumerate(names):
            with (tmp/name).open('xb') as out:
                out.truncate(sizes[i]);
                for part,o,b in payload:
                    if part==i:out.seek(o);out.write(b)
                out.flush();need(os.fstat(out.fileno()).st_blocks*512<12*2**20,'not sparse')
        env=dict(PATH='/usr/bin:/bin',HOME=folder,CUDA_VISIBLE_DEVICES=svc.GPU,CUDA_DEVICE_ORDER='PCI_BUS_ID',LC_ALL='C')
        args=[str(exe),'--model',str(tmp/names[0]),'--serve','--gpu','0','--max-running','1','--max-context','8192','--ple-io','direct','--kv','fp8','--ram-reserve-mib','8192','--vram-reserve-mib','2304','--resident-budget-gib','59.50','--gpu-plan']
        for label in ['plan','diag']:
            if label=='diag':
                if not (work/'bin/basalt').exists():break
                args[0]=str(work/'bin/basalt')
            r=sp.run(args,cwd=folder,env=env,timeout=60,capture_output=True);print(r.stderr.decode()[:560]);print(r.stdout.decode()[:1600]);r.check_returncode();(work/(label+'.json')).write_bytes(r.stdout);(work/(label+'.log')).write_bytes(r.stderr)
if __name__=='__main__':{'screen':screen,'plan':plan}[sys.argv[1]]()
