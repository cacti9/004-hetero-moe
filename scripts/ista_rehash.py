#!/usr/bin/python3
"""T189 single authorized read; run only in the bounded private service."""
import datetime, fcntl, hashlib, json, os, stat, struct, time
from pathlib import Path

S = Path('.scratch')
OUT = S/'T189'
PACK = S/'T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
EXPECTED = '8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae'
SIZE = 241049124689

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while b := f.read(1024*1024): h.update(b)
    return h.hexdigest()

def pin(path, expected):
    b = path.read_bytes()
    assert hashlib.sha256(b).hexdigest() == expected, str(path)
    return b

def info(st):
    return {k: getattr(st, 'st_'+k) for k in ('dev','ino','size','ctime_ns','mtime_ns','mode','uid','gid','nlink')}

def main():
    # A durable exclusive marker makes accidental second full scans fail closed.
    marker = os.open(OUT/'attempted', os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
    os.write(marker, b'T189 one attempt\n'); os.fsync(marker); os.close(marker)
    receipt = {'task':'T189', 'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(), 'path':str(PACK), 'expected_sha256':EXPECTED, 'expected_size':SIZE, 'status':'failure'}
    locks=[]; fd=None; start=time.monotonic()
    try:
        for path in (S/'T050/download.lock', S/'T042/download.lock'):
            lock=os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
            locks.append(lock); fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        receipt['locks']=['T050/download.lock','T042/download.lock']
        api=json.loads(pin(S/'T048/biomanticus-pinned.json','88d9b9b880741a0bce1e291a0b2b59d64607a2523a4b69b254a5571d7d36ef0b'))
        assert api['sha']=='ed00b24c5d3ceae144c645eabb262fb964266a49'
        (lfs,)=[r['lfs'] for r in api['siblings'] if 'lfs' in r]
        assert (lfs['size'],lfs['sha256'])==(SIZE,EXPECTED)
        assert any(x.startswith('SHA256 PASS '+EXPECTED+' ') for x in (S/'T050/download.log').read_text().splitlines())
        header=pin(S/'T049/header','07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a')
        sections={}
        for i in range(struct.unpack_from('<I',header,12)[0]):
            name,offset,size,sha=struct.unpack_from('<64sQQ32s',header,64+128*i)
            sections[name.rstrip(b'\0').decode()]=(offset,size,sha.hex())
        archival={'header':hashlib.sha256(header).hexdigest()}
        for name in ('meta','experts.layout'):
            offset,size,sha=sections[name]
            data=pin(S/'T049'/name,sha); assert len(data)==size
            archival[name]={'offset':offset,'size':size,'sha256':sha}
        receipt['archival']=archival
        binary=S/'T041/bin/basalt'; bh=digest(binary)
        receipt['t041_binary']={'path':str(binary),'size':binary.stat().st_size,'sha256':bh}
        assert (binary.stat().st_size,bh)==(105834720,'303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422')
        fd=os.open(PACK,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        before=os.fstat(fd); path_before=os.stat(PACK,follow_symlinks=False)
        receipt['fd_before']=info(before); receipt['path_before']=info(path_before)
        assert stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode)==0o600 and before.st_uid==os.getuid() and before.st_nlink==1 and before.st_size==SIZE
        assert info(before)==info(path_before)
        for advice in ('POSIX_FADV_SEQUENTIAL','POSIX_FADV_NOREUSE'):
            if hasattr(os,advice) and hasattr(os,'posix_fadvise'):
                try: os.posix_fadvise(fd,0,0,getattr(os,advice))
                except OSError: pass
        h=hashlib.sha256(); count=0
        while True:
            b=os.read(fd,4*1024*1024)
            if not b: break
            h.update(b); count+=len(b)
        after=os.fstat(fd); path_after=os.stat(PACK,follow_symlinks=False)
        receipt.update(bytes_read=count,sha256=h.hexdigest(),fd_after=info(after),path_after=info(path_after))
        assert info(before)==info(after)==info(path_after)
        assert count==SIZE and h.hexdigest()==EXPECTED
        receipt['status']='pass'
    except Exception as e:
        receipt['error']=repr(e)
    finally:
        receipt['elapsed_seconds']=round(time.monotonic()-start,3)
        receipt['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        p=OUT/'receipt.json'
        rfd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(rfd,'w') as f:
            json.dump(receipt,f,indent=2,sort_keys=True); f.write('\n'); f.flush(); os.fsync(f.fileno())
        if fd is not None: os.close(fd)
        for lock in locks: os.close(lock)
    print(json.dumps(receipt,sort_keys=True),flush=True)
    if receipt['status']!='pass': raise SystemExit(1)

if __name__=='__main__': main()
