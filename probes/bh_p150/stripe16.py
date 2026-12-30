"""T424, local file IO only. Construct odd-expert stripe without mutating pack or T400."""
import concurrent.futures as cf,hashlib,json,mmap,os,shutil,subprocess as sp,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bank14 as b
from bank14 import SRC as R, S, DEST, mx, need, stamp, sync_dir
T=S/'T424'; folder=DEST/'mxfp4-stripe';name='odd-experts.bin';data=folder/name
size=R*7680;off=14680064;pack=mx.PARTS[0];other=b.old/'bank.bin';G=2**30
peak=[0,0];low=[1<<63]*2

def health(extra=0):
    for i,base in enumerate((pack,DEST)):
        free=shutil.disk_usage(base).free;low[i]=min(low[i],free)
        need(free>=62*G+(extra if i else 0),'disk headroom')
        nv=Path('/sys/class/nvme')/f'nvme{i}'
        temps=[int(p.read_text()) for p in nv.glob('hwmon*/temp*_input')]
        need(temps and min(temps)>0 and max(temps)<80000,'NVMe temperature')
        peak[i]=max(peak[i],max(temps))
        for p in ('correctable','nonfatal','fatal'):
            rows=(nv/'device'/('aer_dev_'+p)).read_text().splitlines()
            need([s.split()[-1] for s in rows if s.startswith('TOTAL_')]==['0'],'NVMe AER')

def direct(p):return os.open(p,os.O_RDONLY|os.O_DIRECT|os.O_NOFOLLOW|os.O_CLOEXEC)
def read(fd,buf,pos):need(os.preadv(fd,[buf],pos)==R,'short direct read')

def bench(paths):
    # Four in-flight records per drive. Different, deterministic permutations of a 9.63 GB span.
    fds=[direct(p) for p in paths];gate=threading.Barrier(4*len(paths));n=512
    def lane(j):
        idx,k=divmod(j,4);base=off if paths[idx]==pack else 0
        with mmap.mmap(-1,R) as buf:
            gate.wait(timeout=15);a=time.monotonic_ns()
            for i in range(k,n,4):read(fds[idx],buf,base+(i*197%n)*R)
            return a,time.monotonic_ns()
    try:
        health()
        with cf.ThreadPoolExecutor(4*len(paths)) as pool:v=list(pool.map(lane,range(4*len(paths))))
        health()
    finally:
        for fd in fds:os.close(fd)
    seconds=lambda x:(max(w[1] for w in x)-min(w[0] for w in x))/1e9
    result=dict(paths=list(map(str,paths)),bytes_each=n*R,seconds=seconds(v),GBs=n*R*len(paths)/1e9/seconds(v),individual=[n*R/1e9/seconds(v[i:i+4]) for i in range(0,len(v),4)])
    print(result,flush=True);return result

def build():
    os.umask(0o077);need(not os.path.lexists(folder) and not (T/'receipt.json').exists(),'fresh stripe required')
    start,_,_,guard,_=b.inputs();need(start==off and R==18800640 and size==144388915200,'geometry')
    for p,dev in [(pack,'/dev/nvme0n1p2'),(DEST,'/dev/nvme1n1p1')]:
        need(sp.check_output(['findmnt','-no','SOURCE','-T',str(p)],text=True).strip().split('[')[0]==dev,'filesystem')
    health(size);benches=[bench(ps) for ps in [[pack],[other],[pack,other]]];guard()
    src=direct(pack);t0=time.monotonic();digest=hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=DEST,prefix='.stage16-') as work:
        root=Path(work)/folder.name;root.mkdir(mode=0o700);p=root/name
        fd=os.open(p,os.O_WRONLY|os.O_DIRECT|os.O_EXCL|os.O_CREAT|os.O_NOFOLLOW,0o600)
        try:
            with mmap.mmap(-1,R) as buf:
                for j in range(7680):
                    if j%128==0:health(size-j*R)
                    read(src,buf,start+(2*j+1)*R);digest.update(buf)
                    need(os.pwritev(fd,[buf],j*R)==R,'short stripe write')
                    if j%960==959:print('built',j+1,time.monotonic()-t0,flush=True)
            os.fchmod(fd,0o400);os.fsync(fd)
        finally:os.close(fd)
        guard();health();need(stamp(p)[2]==size,'stripe length');t1=time.monotonic();odd=direct(p)
        readback=hashlib.sha256();checks=0
        try:
            with mmap.mmap(-1,R) as buf,mmap.mmap(-1,R) as ref:
                for j in range(7680):
                    if j%192==0:health()
                    read(odd,buf,j*R);readback.update(buf)
                need(readback.digest()==digest.digest(),'full readback')
                for l in range(40):
                    health()
                    for e in (0,1,2,127,128,255,382,383):
                        i=384*l+e;read(src,ref,start+i*R)
                        read(odd if e%2 else src,buf,((l*192+e//2)*R if e%2 else start+i*R))
                        with memoryview(ref) as a,memoryview(buf) as z:need(a==z,'layer parity')
                        checks+=1
        finally:os.close(odd);os.close(src)
        health();guard();sync_dir(root);need(not os.path.lexists(folder),'destination changed');root.rename(folder);sync_dir(DEST)
    benches.append(bench([pack,data]));guard();health()
    result=dict(source=mx.RECEIPT,offset=start,stride=R,records=7680,stamp=stamp(data),path=str(data),sha256=digest.hexdigest(),readback=readback.hexdigest(),checks=checks,bench=benches,peak_mC=peak,min_free=low,build_s=t1-t0,verify_plus_bench_s=time.monotonic()-t1)
    with (T/'receipt.json').open('x') as f:json.dump(result,f,sort_keys=True);f.flush();os.fsync(f.fileno())
    sync_dir(T);print('PASS',b.sha(T/'receipt.json'),result,flush=True)
if __name__=='__main__':build()
