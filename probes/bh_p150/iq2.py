"""T393. Verify pinned metadata, fetch one single-file IQ2, then read it back before use."""
import os,sys,time,json,hashlib,shutil,struct,stat,fcntl,urllib.request as net,concurrent.futures as cf
from pathlib import Path
lab=Path(__file__).resolve().parents[2]; work=lab/'.scratch/T393'; src=work/'void-mckenzie'
root=Path.home()/'p150-iq2';name='DeepSeek-V4.1-Flash-1214-UD-IQ2_XXS-IQ4NL.basalt';pack=root/name
repo='void-mckenzie/DeepSeek-V4.1-Flash-1214-UD-IQ2_XXS-IQ4NL-Basalt';rev='1b36d987ddda2c2b6d2aa374c2ba7cb924f4ff46'
url='https://huggingface.co/'+repo+'/resolve/'+rev+'/'+name
size=285468907046;sha='12e361b4c3b134e1b1fca554b26166f271b6867d28715b6b77f784f826d8e3e0'
G=2**30;chunk=128*2**20;headsha='10a1725e287cc2738ee8614a7fa260202c7720b0c6b1347d6940a3513685d2f5'
def need(x):
    if not x:raise ValueError('IQ2 check failed')
def digest(b):return hashlib.sha256(b).hexdigest()
def sections(b):
    s={};prev=65536
    for i in range(14):
        n,p,k,h=struct.unpack_from('<64sQQ32s',b,64+128*i);n=n.rstrip(b'\0').decode();need(n not in s and p>=prev and k>0);prev=p+k;s[n]=(p,k,h.hex())
    need(prev==struct.unpack_from('<Q',b,16)[0]);return s
def precheck():
    m=json.loads((work/'void-mckenzie.repo').read_bytes());f,=[x for x in m['siblings'] if x['rfilename']==name];need(m['id']==repo and m['sha']==rev and (f['size'],f['lfs']['sha256'])==(size,sha))
    b=(src/'header').read_bytes();need(digest(b)==headsha and struct.unpack_from('<8sIIQI',b)==(b'BASALTMF',3,14,size,0));s=sections(b)
    old=lab/'.scratch/T049';v=sections((old/'header').read_bytes());need(s.keys()==v.keys())
    for k in ['engram','dspark/gguf','tokenizer/vocab.json','tokenizer/merges.txt','tokenizer/token_type.json','tokenizer/tokenizer.json']:need(s[k][1:]==v[k][1:])
    for k in ['meta','experts.layout']:
        data=(src/k).read_bytes();need((len(data),digest(data))==s[k][1:])
    meta=json.loads((src/'meta').read_bytes());old=json.loads((old/'meta').read_bytes());need(meta['arch']=='deepseek41' and meta['engram']['type']=='IQ4_NL')
    for k in ('geometry','engram','dspark'):need(all(meta[k][a]==b for a,b in old[k].items()))
    need(meta['geometry']['swiglu_clamp_exp']==[10.]*40 and s['engram'][0]%4096==0)
    rows=(src/'experts.layout').read_text().splitlines();need(len(rows)==41 and rows[0].startswith('# experts v5:'))
    widths={19:50,16:66,17:74,22:82,18:98,10:84};total=0
    for i,r in enumerate(rows[1:]):
        l,gu,d,off,n=map(int,r.split());need(l==i and off==total and n==5120*2304//256*(2*widths[gu]+widths[d]));total+=384*n
    need(total==s['experts'][1]==156881387520);print('IQ2 header/layout, PLE and geometry OK; routed bpw',total*8/(5120*2304*3*384*40),flush=True);return s

def space(remaining=0):
    need(shutil.disk_usage(root).free>=remaining+68*G and shutil.disk_usage(lab).free>=62*G and lab.stat().st_dev!=root.stat().st_dev)
def identity(p):
    s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600);return [s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns]
def download():
    os.umask(0o077);s=precheck();root.mkdir(mode=0o700,exist_ok=True);need(root.resolve()==root and root.stat().st_uid==os.getuid() and stat.S_IMODE(root.stat().st_mode)==0o700)
    lock=(work/'download.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);need(not os.path.lexists(pack));partial=root/(name+'.partial');state=work/'ranges';state.mkdir(exist_ok=True)
    fd=os.open(partial,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);identity(partial);space(max(0,size-os.fstat(fd).st_blocks*512));os.ftruncate(fd,size)
    def get(start):
        end=min(start+chunk,size);marker=state/str(start)
        if marker.exists() and digest(os.pread(fd,end-start,start))==marker.read_text():return
        for trial in range(6):
            space();req=net.Request(url+f'?download=true&offset={start}&trial={trial}',headers={'Range':f'bytes={start}-{end-1}','Accept-Encoding':'identity'})
            try:
                with net.urlopen(req,timeout=90) as r:
                    need(r.url.startswith('https://') and r.status==206 and r.headers.get('Content-Range')==f'bytes {start}-{end-1}/{size}')
                    pos=start;h=hashlib.sha256()
                    while pos<end:
                        b=r.read(min(2**20,end-pos));need(b and os.pwrite(fd,b,pos)==len(b));pos+=len(b);h.update(b)
                    need(not r.read(1))
                marker.write_text(h.hexdigest());return
            except Exception as e:
                print('retry',start,trial,type(e).__name__,getattr(e,'code',''),flush=True)
                if trial==5:raise RuntimeError('range failed') from None
                time.sleep(2**trial)
    t=time.monotonic()
    with cf.ThreadPoolExecutor(4) as pool:
        offsets=iter(range(0,size,chunk))
        while batch:=[x for _,x in zip(range(16),offsets)]:
            list(pool.map(get,batch));n=min(batch[-1]+chunk,size);print(n,'of',size,round(n/1e6/(time.monotonic()-t),2),'MB/s',flush=True)
    os.fsync(fd);space();before=identity(partial);need(os.pread(fd,65536,0)==(src/'header').read_bytes())
    for k in ('meta','experts.layout'):need(os.pread(fd,s[k][1],s[k][0])==(src/k).read_bytes())
    print('readback',flush=True)
    with partial.open('rb') as f:need(hashlib.file_digest(f,'sha256').hexdigest()==sha)
    need(before==identity(partial) and not os.path.lexists(pack));os.close(fd);partial.rename(pack)
    with (work/'receipt.json').open('x') as f:json.dump(dict(path=str(pack),identity=identity(pack),sha=sha,rev=rev,header=headsha,seconds=time.monotonic()-t),f)
    print('SHA256 PASS',sha,flush=True)
if __name__=='__main__':{'precheck':precheck,'download':download}[sys.argv[1]]()
