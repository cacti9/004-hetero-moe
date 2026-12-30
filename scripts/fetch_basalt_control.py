"""Resume verified HTTP ranges for one pinned public Basalt control pack."""
import concurrent.futures, fcntl, hashlib, os, shutil, time, urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]/'.scratch/T042'
name = 'DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt'
url = 'https://huggingface.co/florian862-art/DeepSeek-V4.1-Flash-1214-STQ-Basalt/resolve/7d64e929da707bb2a2e4a06135e9c7aa5522d295/'+name
size = 300093740257
sha = '62ba6501ffaea903b00b5cd0ff85d67a793856a969cc2423c51b8d9518f57e75'
chunk = 128*1024**2
os.umask(0o077)
lock = (root/'download.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
if (root/name).exists(): raise SystemExit('destination exists')
partial = root/(name+'.partial')
fd = os.open(partial,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
if shutil.disk_usage(root).free+os.fstat(fd).st_blocks*512 < size+64*1024**3: raise SystemExit('low disk')
os.ftruncate(fd,size)
state = root/'ranges'
state.mkdir(exist_ok=True)

def get(start):
    end = min(start+chunk,size)
    marker = state/str(start)
    if marker.exists() and hashlib.sha256(os.pread(fd,end-start,start)).hexdigest()==marker.read_text():return
    for attempt in range(6):
        try:
            req = urllib.request.Request(url+f'?download=true&offset={start}&try={attempt}',headers={'Range':f'bytes={start}-{end-1}','Accept-Encoding':'identity'})
            with urllib.request.urlopen(req,timeout=90) as resp:
                if resp.status!=206 or resp.headers.get('Content-Range')!=f'bytes {start}-{end-1}/{size}' or not resp.url.startswith('https://'):raise ValueError('range mismatch')
                pos=start
                h=hashlib.sha256()
                while pos<end:
                    b=resp.read(min(2**20,end-pos))
                    if not b or os.pwrite(fd,b,pos)!=len(b):raise OSError('short transfer')
                    pos+=len(b); h.update(b)
                if resp.read(1):raise ValueError('overflow')
            marker.write_text(h.hexdigest());return
        except Exception as e:
            print('failed range',start,attempt,type(e).__name__,getattr(e,'code',''),flush=True)
            if attempt==5: raise RuntimeError('range failed') from None
            time.sleep(2**attempt)

start=time.monotonic()
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    offsets=iter(range(0,size,chunk))
    while batch:=[x for _,x in zip(range(16),offsets)]:
        for _ in pool.map(get,batch):pass
        print(time.strftime('%FT%T'),min(batch[-1]+chunk,size),'of',size,flush=True)
os.fsync(fd);os.close(fd)
with partial.open('rb') as f:
    if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise SystemExit('SHA256 mismatch')
partial.rename(root/name)
print('SHA256 PASS',sha,time.monotonic()-start,flush=True)
