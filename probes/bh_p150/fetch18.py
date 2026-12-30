"""T430 resumable, idle-class STQ acquisition. Only a verified readback may be published."""
import concurrent.futures as cf,fcntl,hashlib,json,os,shutil,stat,sys,time,subprocess as sp,urllib.request as net
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen18 import stage,root,dest,rev,repo,name,size,expected,need,stamp,sha,sync_dir,screen,G,RESOURCE_FS,HOME_FS,pinned
chunk=128*2**20;partial=root/(name+'.partial');state=stage/'ranges';receipt=stage/'receipt.json'
def priority():
    need(sp.check_output(['ionice','-p',str(os.getpid())],text=True).strip()=='idle' and os.nice(0)>=15,'require ionice -c3 nice -n19')
def space(extra=0):
    need(shutil.disk_usage(stage).free>=92*G+extra and shutil.disk_usage(Path.home()).free>=60*G,'reserve')
def directory(p):
    s=p.lstat();need(p.resolve()==p and s.st_uid==os.getuid() and stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode)==0o700 and s.st_dev==stage.stat().st_dev,'directory')
def mount():
    for p,val in [(stage,RESOURCE_FS),(root.parent,RESOURCE_FS),(Path.home(),HOME_FS)]:
        need(sp.check_output(['findmnt','-nro','UUID','-T',p],text=True).strip()==val,'filesystem')
def verify(fd,path,payload):
    print('full SHA-256 readback',flush=True);h=hashlib.sha256();old=stamp(path)
    for off,b in payload:need(os.pread(fd,len(b),off)==b,'metadata mismatch')
    for start in range(0,size,4*2**20):
        if start%G==0:space();priority()
        count=min(size-start,4*2**20);block=os.pread(fd,count,start);need(len(block)==count,'short readback');h.update(block)
        os.posix_fadvise(fd,start,count,os.POSIX_FADV_DONTNEED)
    need(stamp(path)==old and h.hexdigest()==expected,'readback mismatch');print('verified',expected,flush=True)
class Redirect(net.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        need(newurl.startswith('https://'),'redirect');return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(fd,offset):
    end=min(offset+chunk,size);marker=state/str(offset);length=end-offset
    if marker.exists():
        need(stamp(marker)[2]==64,'marker')
        if hashlib.sha256(os.pread(fd,length,offset)).hexdigest()==marker.read_text():return 0
    url=f'https://huggingface.co/{repo}/resolve/{rev}/{name}'
    for n in range(9):
        space();req=net.Request(url+f'?download=true&offset={offset}&trial={n}',headers={'Range':f'bytes={offset}-{end-1}','Accept-Encoding':'identity'})
        try:
            with net.build_opener(Redirect()).open(req,timeout=90) as r:
                need(r.status==206 and r.headers['Content-Range']==f'bytes {offset}-{end-1}/{size}' and r.headers.get('Content-Encoding','identity')=='identity','range')
                h=hashlib.sha256();pos=offset
                while pos<end:
                    b=r.read(min(2**20,end-pos));need(b and os.pwrite(fd,b,pos)==len(b),'short transfer');pos+=len(b);h.update(b)
                need(not r.read(1),'long range')
            os.fdatasync(fd);os.posix_fadvise(fd,offset,length,os.POSIX_FADV_DONTNEED)
            tmp=state/(str(offset)+'.new');tmp.write_text(h.hexdigest());os.replace(tmp,marker);return length
        except Exception as ex:
            print('retry',offset,n,type(ex).__name__,getattr(ex,'code',''),flush=True)
            if n==8:raise RuntimeError('range retries exhausted') from None
            time.sleep(2**n)
def main(check):
    os.umask(0o077);priority();mount();directory(stage);start=time.monotonic()
    payload,_=screen();pinned(stage/'screen.json','728bb889416a88c8d4783f64c630621de2fe58df32d9799caffc6acc0213c99d')
    if check:
        space(size);need(not os.path.lexists(root),'target exists');print('PASS pre-acquisition',RESOURCE_FS,(shutil.disk_usage(stage).free-size)/G);return
    with (stage/'download.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);need(not os.path.lexists(receipt),'already sealed')
        for p in [root,state]:p.mkdir(mode=0o700,exist_ok=True);directory(p)
        need(set(root.iterdir())<={dest,partial} and not (os.path.lexists(dest) and os.path.lexists(partial)),'unexpected files')
        ready=os.path.lexists(dest);path=dest if ready else partial
        if os.path.lexists(path):need(stamp(path)[2] in (0,size) and stat.S_IMODE(path.stat().st_mode)==0o600,'partial')
        with path.open('rb' if ready else ('r+b' if path.exists() else 'x+b'),buffering=0) as f:
            fd=f.fileno();fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);need(os.path.samestat(os.fstat(fd),path.lstat()),'identity')
            if not ready:
                space(max(0,size-path.stat().st_blocks*512));f.truncate(size);os.posix_fallocate(fd,0,size);space();print('reserved',size,flush=True)
                with cf.ThreadPoolExecutor(4) as pool:
                    got=0
                    for i,n in enumerate(pool.map(lambda o:fetch(fd,o),range(0,size,chunk),buffersize=12),1):
                        got+=n
                        if i%16==0 or i*chunk>=size:print(min(size,i*chunk),'of',size,round(got/1e6/(time.monotonic()-start),2),'MB/s',flush=True)
                os.fsync(fd)
            need(stamp(path)[2]==size,'length');verify(fd,path,payload);mount();space()
            if not ready:
                need(not os.path.lexists(dest) and os.path.samestat(os.fstat(fd),path.lstat()),'publication');path.rename(dest);sync_dir(root)
            info=dict(repo=repo,rev=rev,uuid=RESOURCE_FS,files=[dict(name=name,sha256=expected,stamp=stamp(dest))],elapsed=time.monotonic()-start,free=shutil.disk_usage(root).free)
            with receipt.open('x') as out:json.dump(info,out,sort_keys=True);out.flush();os.fsync(out.fileno())
            sync_dir(stage);print('PASS T430',sha(receipt),flush=True)
if __name__=='__main__':main({'check':True,'download':False}[sys.argv[1]])
