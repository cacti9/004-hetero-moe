"""T430: target-specific locks only; never acquire or alter serving locks."""
import os,sys,stat,shutil,subprocess as sp,fcntl,contextlib,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bank14 as b
from bank14 import LAB,DEST,S,need,stamp,sync_dir
work=S/'T430'
files={S/'T384/source.bin':10553063,S/'T400/source.bin':10587563}
def free():return shutil.disk_usage(LAB).free
def inventory():
    for path,ino in files.items():
        st=path.lstat();parent=path.parent.lstat()
        need(stamp(path)[:3]==[LAB.stat().st_dev,ino,28200960000] and stat.S_IMODE(st.st_mode)==0o600 and parent.st_uid==os.getuid() and parent.st_mode==stat.S_IFDIR|0o700,'target')
    return {str(p):stamp(p) for p in files}
def protected():
    items=[DEST/'T400/dual_hot',DEST/'mxfp4_hot',S/'T050',Path.home()/'p150-mxfp4']
    return {str(p):stamp(p) for d in items for p in d.iterdir() if p.is_file()}
def check_open(p):
    for cmd in (['fuser','-I'],['lsof','-nP','-t','--']):
        r=sp.run([*cmd,str(p)],text=True,capture_output=True,timeout=15)
        need(r.returncode==0 and r.stdout.split()==[str(os.getpid())] and (r.stderr.strip()==str(p)+':' if cmd[0]=='fuser' else not r.stderr),str(r))
def run(apply):
    os.umask(0o077)
    need(LAB==Path.home()/'ResourceVol/repos/my-labs/004-hetero-moe' and sp.check_output(['findmnt','-nro','UUID,FSTYPE','-T',LAB],text=True).strip()=='6961fa3a-b9ba-2556-2dd3-a3e82b23b539 btrfs','mount')
    with contextlib.ExitStack() as s:
        _,_,_,guard,_=b.inputs();inv=inventory();keep=protected();before=free()
        need(not ({tuple(x[:2]) for x in inv.values()} & {tuple(x[:2]) for x in keep.values()}),'protected overlap')
        fds={}
        for p in [work,*[p.parent for p in files],*files]:
            fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC);s.callback(os.close,fd);fds[p]=fd
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);need(os.path.samestat(os.fstat(fd),p.lstat()),'identity')
        for p in files:check_open(p)
        guard();need(inventory()==inv and protected()==keep,'changed')
        if not apply:return print('PASS targets',inv,before)
        d=dict(before=before,removed=inv,protected=hashlib.sha256(json.dumps(keep,sort_keys=True).encode()).hexdigest())
        with (work/'clean-start.json').open('x') as f:json.dump(d,f);f.flush();os.fsync(f.fileno())
        sync_dir(work)
        for p in files:
            check_open(p);need(stamp(p)==inv[str(p)] and os.path.samestat(os.fstat(fds[p]),p.lstat()),'changed before unlink')
            os.unlink('source.bin',dir_fd=fds[p.parent]);os.fsync(fds[p.parent]);need(os.fstat(fds[p]).st_nlink==0,'link')
    guard();need(protected()==keep and not any(os.path.lexists(p) for p in files),'post')
    d['after']=free();d['removed_bytes']=sum(v[2] for v in inv.values())
    with (work/'clean.json').open('x') as f:json.dump(d,f);f.flush();os.fsync(f.fileno())
    sync_dir(work);print(d)
if __name__=='__main__':run({'check':False,'apply':True}[sys.argv[1]])
