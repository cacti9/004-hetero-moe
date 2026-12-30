"""Phase 12B. Resumable pinned ranges on home; publish only after full local SHA-256 verification."""
import concurrent.futures as cf,fcntl,hashlib,json,os,shutil,stat,sys,time,urllib.request as net
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[2]/'scripts')]
from screen12 import G,lab,base,repo,rev,names,sizes,sha,screen,pinned,need
from install_p150 import HOME,stamp,sha as file_sha,sync_dir
from p150_service import HOME_FS,RESOURCE_FS,command
stage=base/'T410';root=HOME/'p150-mxfp4';chunk=128*2**20
retirement='7983b4d9365c409a8c7f8826f4d8dae8c518373467815c4a69197ac3d500339a'

def space(extra=0):
    need(shutil.disk_usage(HOME).free>=68*G+extra and shutil.disk_usage(lab).free>=64*G,'reserve')

def check_dir(p):
    s=p.lstat();need(p.resolve()==p and s.st_uid==os.getuid() and stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode)==0o700,'unsafe directory')

def verify_part(i,path,payload):
    identity=stamp(path);need(identity[2]==sizes[i] and stat.S_IMODE(path.stat().st_mode)==0o600,'part metadata')
    with path.open('rb') as f:
        for part,o,b in payload:
            if i==part:need(os.pread(f.fileno(),len(b),o)==b,'T409 metadata mismatch')
    print('readback',i+1,flush=True);need(file_sha(path)==sha[i] and stamp(path)==identity,'SHA256 or identity mismatch')
    print('SHA256 PASS',i+1,sha[i],flush=True)

def download():
    os.umask(0o077);payload=screen();pinned(stage/'retirement.json',retirement);check_dir(stage)
    for p,fs in ((HOME,HOME_FS),(lab,RESOURCE_FS)):need(command('findmnt','-nro','UUID','-T',str(p))==fs,'filesystem')
    lock=(stage/'download.lock').open('rb');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    need(not os.path.lexists(stage/'receipt.json') and not os.path.lexists(HOME/'p150-iq2'),'unexpected prior state')
    root.mkdir(mode=0o700,exist_ok=True);check_dir(root);need(root.stat().st_dev==HOME.stat().st_dev,'wrong mount')
    dest=[root/n for n in names];src=[root/(n+'.partial') for n in names]
    need(set(root.iterdir())<=set(dest+src),'unexpected files')
    extra=sum(sizes);start=time.monotonic();receipts=[]
    for i in range(2):
        need(not (dest[i].exists() and src[i].exists()),'duplicate')
        for p in (src[i],dest[i]):
            if os.path.lexists(p):
                need(stamp(p)[2]==sizes[i] and stat.S_IMODE(p.stat().st_mode)==0o600,'size or mode');extra-=min(sizes[i],p.stat().st_blocks*512)
    space(extra)
    for i,n in enumerate(sizes):
        ready=dest[i].exists();path=dest[i] if ready else src[i];url=f'https://huggingface.co/{repo}/resolve/{rev}/{names[i]}'
        if not ready:
            state=stage/f'ranges-{i}';state.mkdir(exist_ok=True);check_dir(state)
            with path.open('a+b') as f:
                need(stamp(path)[2] in (0,n),'file size');f.truncate(n)
            with path.open('r+b',buffering=0) as f:
                fd=f.fileno();fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);need(os.path.samestat(os.fstat(fd),path.lstat()),'identity');os.posix_fallocate(fd,0,n);space()
                def get(o):
                    end=min(o+chunk,n);marker=state/str(o)
                    if marker.exists() and hashlib.sha256(os.pread(fd,end-o,o)).hexdigest()==marker.read_text():return 0
                    for trial in range(8):
                        space();req=net.Request(url+f'?download=true&offset={o}&trial={trial}',headers={'Range':f'bytes={o}-{end-1}','Accept-Encoding':'identity'})
                        try:
                            with net.urlopen(req,timeout=90) as r:
                                need(r.url.startswith('https://') and r.status==206 and r.headers['Content-Range']==f'bytes {o}-{end-1}/{n}','HTTP range')
                                pos=o;h=hashlib.sha256()
                                while pos<end:
                                    b=r.read(min(2**20,end-pos));need(b and os.pwrite(fd,b,pos)==len(b),'short transfer');pos+=len(b);h.update(b)
                                need(not r.read(1),'long transfer')
                            marker.write_text(h.hexdigest());return end-o
                        except Exception as e:
                            print('retry',i+1,o,trial,type(e).__name__,getattr(e,'code',''),flush=True)
                            if trial==7:raise RuntimeError('range failed') from None
                            time.sleep(2**trial)
                t=time.monotonic();received=0
                with cf.ThreadPoolExecutor(5) as pool:
                    for count,got in enumerate(pool.map(get,range(0,n,chunk),buffersize=18),1):
                        received+=got
                        if count%16==0 or count*chunk>=n:print('part',i+1,min(n,count*chunk),'of',n,round(received/1e6/(time.monotonic()-t),2),'MB/s',flush=True)
                os.fsync(fd);space()
        verify_part(i,path,payload)
        if not ready:
            need(not os.path.lexists(dest[i]),'destination exists');path.rename(dest[i]);sync_dir(root)
        receipts.append(dict(name=names[i],sha256=sha[i],stamp=stamp(dest[i])))
    space();need(all(stamp(p)==r['stamp'] for p,r in zip(dest,receipts)),'publication drift')
    with (stage/'receipt.json').open('x') as f:
        json.dump(dict(repo=repo,rev=rev,files=receipts,elapsed=time.monotonic()-start),f,sort_keys=True);f.flush();os.fsync(f.fileno())
    sync_dir(stage);print('PASS T410',file_sha(stage/'receipt.json'),flush=True)
if __name__=='__main__' and sys.argv[1:]==['download']:download()
