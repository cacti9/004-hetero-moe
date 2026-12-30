"""T447: host-only creation and direct verification of the variable-width STQ odd records."""
import ctypes, hashlib, json, mmap, os, shutil, sys, time
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1]/'scripts')]
import p150_service as svc
from install_p150 import HOME, LAB, sha, stamp, sync_dir, need
import screen18 as s
from stripe16 import health as nv_health, peak

T=LAB/'.scratch/T447'; root=HOME/'p150-stq225-stripe'; data=root/'odd-experts.bin'; receipt=T/'receipt.json'
source=svc.stq.PACK; origin=14680064; total=153566576640; size=76723077120; G=2**30
layout=s.stage/'experts.layout'; layout_pin='f8e00bacffe66bd6003d3edaa6c5e1f056c772769f550eb963123b13ab6ffede'
low=[1<<63]*2

def health(extra=0):
    nv_health()
    for i,p in enumerate((HOME,source)):
        free=shutil.disk_usage(p).free;low[i]=min(free,low[i]);need(free>=62*G+(extra if not i else 0),'disk reserve')

def records():
    need(sha(layout)==layout_pin,'v8 layout')
    table=s.st.parse_header(s.st.load_tools(False),(s.stage/'header').read_bytes(),s.size)[3]
    need(table['experts'][1:3]==(origin,total),'experts range')
    with source.open('rb') as f:
        need(f.read(65536)==(s.stage/'header').read_bytes(),'actual header')
        _,o,n,h=table['experts.layout'];f.seek(o);need(h.hex()==layout_pin and f.read(n)==layout.read_bytes(),'embedded layout')
    rows=layout.read_text().splitlines()[1:];need(len(rows)==15400,'layout length')
    off=origin;out=0;result=[]
    for l in range(40):
        layer=rows[l*385:(l+1)*385];need(int(layer[0].split()[3])==off-origin,'layer offset')
        for e,line in enumerate(layer[1:]):
            tag,*values=line.split();a,b,g,d,u,n=map(int,values)
            need((tag,a,b,u,d)==('e',l,e,g,g+1) and 195<=g<=200 and n==92160*(72+4*(g-192)+2*(d-192))+44544 and n%4096==3584,'expert geometry')
            result.append((off,n,out if e%2 else off));off+=n
            if e%2:out+=n+512
    need(off==origin+total and out==size and len(result)==15360,'stripe extent')
    return result

def mounts():
    for p,uuid,dev in [(HOME,svc.HOME_FS,'/dev/nvme1n1p2'),(source,svc.RESOURCE_FS,'/dev/nvme0n1p1')]:
        need(svc.command('findmnt','-nro','UUID','-T',str(p))==uuid and svc.command('findmnt','-nro','SOURCE','-T',str(p)).split('[')[0]==dev,'storage map')

def write(obj,p):
    with p.open('x') as f:json.dump(obj,f,sort_keys=True);f.flush();os.fsync(f.fileno())
    sync_dir(p.parent)

def build():
    os.umask(0o077);health(size);mounts();svc.journal()
    _,_,guard=svc.artifacts(svc.stq.DUAL,262144);rows=records();guard()
    need(not os.path.lexists(root) and not receipt.exists(),'new stripe required')
    root.mkdir(mode=0o700);sync_dir(HOME);need(root.resolve()==root,'stripe root')
    src=os.open(source,os.O_RDONLY|os.O_DIRECT|os.O_NOFOLLOW);flags=os.O_DIRECT|os.O_NOFOLLOW
    start=time.monotonic();digests=[];times=[];zero=bytes(512)
    memcmp=ctypes.CDLL(None).memcmp;memcmp.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t];memcmp.restype=ctypes.c_int
    with mmap.mmap(-1,11288064+8192) as buf,mmap.mmap(-1,11288064+4096) as dst:
        a=ctypes.addressof(ctypes.c_char.from_buffer(buf));b=ctypes.addressof(ctypes.c_char.from_buffer(dst))
        for verify in (False,True):
            fd=os.open(data,flags|(os.O_RDONLY if verify else os.O_EXCL|os.O_CREAT|os.O_WRONLY),0o600)
            digest=hashlib.sha256();t=time.monotonic()
            try:
                for j,(pos,n,out) in enumerate(rows[1::2]):
                    if j%96==0:health(0 if verify else size-out);guard()
                    skip=pos%4096;span=(n+skip+4095)//4096*4096
                    with memoryview(buf)[:span] as read, memoryview(dst)[:n+512] as block:
                        need(os.preadv(src,[read],pos-skip)==span,'short source read')
                        if verify:
                            need(os.preadv(fd,[block],out)==len(block) and not memcmp(a+skip,b,n) and block[n:]==zero,f'odd parity {j}')
                        else:
                            block[:n]=read[skip:skip+n];block[n:]=zero
                            need(os.pwritev(fd,[block],out)==len(block),'short stripe write')
                        digest.update(block)
                    if j%960==959:print('readback' if verify else 'build',j+1,time.monotonic()-start,flush=True)
                if not verify:os.fchmod(fd,0o400);os.fsync(fd);sync_dir(root)
            finally:os.close(fd)
            digests.append(digest.hexdigest());times.append(time.monotonic()-t)
    os.close(src);health();guard();mounts();svc.journal()
    need(digests[0]==digests[1] and stamp(data)[2]==size and data.stat().st_dev==HOME.stat().st_dev,'readback')
    result=dict(path=str(data),uuid=svc.HOME_FS,stamp=stamp(data),source=stamp(source),source_uuid=svc.RESOURCE_FS,source_sha=svc.stq.DIGEST,layout=layout_pin,bytes=size,odd=7680,alignment=4096,pad=512,sha256=digests[0],readback=digests[1],seconds=times,min_free=low,peak_mC=peak)
    write(result,receipt);print('PASS',sha(receipt),result,flush=True)
SEAL='db3d0e02cc32a0db134bcee41ea62769a858e643c97d04f9e2cae43904d20108'

def sealed():
    health();mounts();need(sha(receipt)==SEAL,'stripe receipt')
    r=json.loads(receipt.read_bytes());_,_,verify=svc.artifacts(svc.stq.DUAL,262144)
    watch={p:stamp(p) for p in (receipt,source,data)}
    need(r['stamp']==watch[data] and r['source']==watch[source] and r['sha256']==r['readback'] and r['uuid']==svc.HOME_FS and r['bytes']==size and r['layout']==layout_pin,'receipt identity')
    def check():
        verify();health()
        for p,st in watch.items():need(stamp(p)==st,'changed '+str(p))
    check();return check

if __name__=='__main__':build()
