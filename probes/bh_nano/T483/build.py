from gate import *
import shutil,resource,time
start=time.monotonic()
root=Path.home()/'p150-nano-bank'
assert not root.exists()
assert Path('gate.log').read_text().splitlines()[-2]=='PASS'
assert shutil.disk_usage(root.parent).free>60*2**30+2*7168*8*442368
root.mkdir(mode=0o700)
with ThreadPoolExecutor(5) as pool,open('banks.sha256','x') as manifest:
    for parity,file in enumerate(('A.bin','B.bin')):
        sha=hashlib.sha256()
        with (root/(file+'.tmp')).open('xb',buffering=0) as dst:
            for o in range(parity,28,2):
                for e in range(512*o,512*(o+1),32):
                    for slot in pool.map(pack,range(e,e+32)):
                        assert dst.write(slot)==8*442368
                        sha.update(slot)
                print('ordinal',o,'bytes',dst.tell(),'elapsed',time.monotonic()-start,'rssKiB',resource.getrusage(0).ru_maxrss,flush=True)
                os.fsync(dst.fileno())
            assert dst.tell()==7168*8*442368
        (root/(file+'.tmp')).rename(root/file)
        print(sha.hexdigest(),file,sep='  ',file=manifest,flush=True)
