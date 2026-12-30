"""T417 CPU-only conversion. No launcher, GPU library, service or network use."""
import ctypes as ct, hashlib, json, os, shutil, struct, subprocess as sp, sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'scripts'))
from install_p150 import LAB, DEST, DUAL_BANK, DUAL_MANIFEST, DUAL_RECEIPT, need, sha, stamp, sync_dir
import p150_native as mx
S=LAB/'.scratch'; work=S/'T417'; old=DEST/DUAL_BANK; bank=work/'mxfp4_hot'
quant=S/'T368/bh-gsq-tp4/src'; profile=S/'T003/basalt/data/profiles/deepseek41-40x384.prof'
SRC=18800640; DST=19906560; first=17; width=75; reuse=37

def pin(p,v):
    need(sha(p)==v,'pin '+str(p))

def inputs():
    pin(S/'T413/result.json','5883ec8379a74c38850e6934b5a83b9a493579aa4d26d5aaf85e3c5de9db770b')
    watched=mx.watch_parts(S/'T410/receipt.json','994ef09e-2b1f-4418-9963-bb685e33dce1')
    pin(DEST/'dual-pins.json',DUAL_MANIFEST);pin(S/'T400/dual_hot/manifest.json',DUAL_RECEIPT)
    files=json.loads((DEST/'dual-pins.json').read_bytes())
    need(files['source']==DUAL_RECEIPT,'old receipt')
    for name in ['bank.bin','ids.bin']:
        p=old/name;watched[p]=stamp(p);need(watched[p][1:]==files['files'][DUAL_BANK+name][1:],'old bank changed')
    pin(DEST/'phase13/pins.json','f6839157e4b77566020ceacd197b99b6faa5b3fe89e39ed213d0effc8b8de936')
    pin(S/'T409/h1','c732c53da8cdd462797a76aa17bc0a1278855b2864cb9c27413d2caad4c06ac4')
    header=(S/'T409/h1').read_bytes();sections={}
    for k in range(12):
        name,start,n,digest,part=struct.unpack_from('<64sQQ32sB',header,64+128*k)
        if not part:sections[name.rstrip(b'\0')]=(start,n,digest)
    start,n,_=sections[b'experts'];off,size,digest=sections[b'experts.layout']
    need((start,n,off,size)==(14680064,15360*SRC,14680064+15360*SRC,1293),'record span')
    with mx.PARTS[0].open('rb') as f:
        need(f.read(len(header))==header,'part header');f.seek(off);layout=f.read(size)
    need(hashlib.sha256(layout).digest()==digest and [list(map(int,line.split())) for line in layout.splitlines()[1:]]==[[l,39,39,l*384*SRC,SRC] for l in range(40)],'layout')
    pin(profile,'4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4')
    rows=[[] for _ in range(40)]
    for l,e in struct.iter_unpack('<HH',profile.read_bytes()[20:20+4*15360]):rows[l].append(e)
    need(all(sorted(r)==list(range(384)) for r in rows),'profile permutations')
    def ids(a):return b''.join(struct.pack('<75i',*r[a:a+width]) for r in rows)
    manifest=json.loads((S/'T400/dual_hot/manifest.json').read_bytes())
    need((old/'ids.bin').read_bytes()==ids(55) and sha(old/'ids.bin')==manifest['ids'] and manifest['rank']==[55,129],'T400 IDs')
    need(first>16 and first+width==55+reuse and all(set(r[:16]).isdisjoint(r[first:first+width]) for r in rows),'disjoint startup')
    def guard():
        need(all(stamp(p)==v for p,v in watched.items()),'input drift')
        need(shutil.disk_usage(S).free>210*2**30 and shutil.disk_usage(Path.home()).free>60*2**30,'storage floor')
    guard();return start,rows,ids(first),guard,manifest

def compile_lib():
    pin(here/'hot_pack.cpp','a3b3866d44eceb0b1cf63c5ffd7763157689f1ca66c8f85364d031646e4dc7fe')
    pin(quant/'bh_gsq_quant.cpp','4751d1536cc10fcf9dac3ced787c25563fe209a10b287671afc989ca6e6fecee')
    pin(quant/'bh_gsq_quant.h','69509c32eec2a7d308f0e714483c2db7e30bbd9e7a612eddd19d38894b7caf83')
    src=(here/'hot_pack.cpp').read_text().split('int main(int argc,char** argv) try {')[0]
    unit=(here/'pack14.cpp').read_text().replace('#define main unused_hot_pack_main\n#include "hot_pack.cpp"\n#undef main',src)
    (work/'pack.cpp').write_text(unit)
    sp.run(['g++','-std=c++20','-O3','-ffp-contract=off','-fopenmp','-I'+str(quant),'-fPIC','-shared',str(work/'pack.cpp'),str(quant/'bh_gsq_quant.cpp'),'-o',str(work/'pack.so')],check=True)
    print('library',sha(work/'pack.so'),flush=True)

def run(smoke):
    need(os.getenv('OMP_NUM_THREADS') in ('4','6') and os.getenv('OMP_DYNAMIC')=='FALSE','bounded threads')
    start,rows,ids,guard,manifest=inputs()
    if smoke:compile_lib()
    need(sha(work/'pack.cpp')==json.loads((work/'smoke.json').read_bytes())['unit'] and sha(work/'pack.so')==json.loads((work/'smoke.json').read_bytes())['lib'] if not smoke else True,'library drift')
    conv=ct.CDLL(str(work/'pack.so')).convert14;conv.argtypes=[ct.c_char_p,ct.c_void_p,ct.c_int];conv.restype=ct.c_int
    output=ct.create_string_buffer(DST);view=memoryview(output).cast('B')
    def convert(f,l,r):
        raw=os.pread(f.fileno(),SRC,start+(l*384+rows[l][r])*SRC)
        need(len(raw)==SRC and conv(raw,output,l*75+r-first)==0,'conversion error');return view
    def equal(g,l,r):
        ref=os.pread(g.fileno(),DST,(l*75+r-55)*DST);need(len(ref)==DST and ref==view,f'overlap mismatch layer {l} rank {r}')
    meta=dict(lib=sha(work/'pack.so'),unit=sha(work/'pack.cpp'),profile=sha(profile),source=mx.RECEIPT,prior=DUAL_RECEIPT)
    with mx.PARTS[0].open('rb') as f,(old/'bank.bin').open('rb') as g:
        os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_RANDOM)
        if smoke:
            for l in [0,19,20,39]:
                for r in [17,54,55,91]:
                    convert(f,l,r)
                    if r>=55:equal(g,l,r)
            guard();(work/'smoke.json').write_text(json.dumps(meta,sort_keys=True));print('PASS 16 samples, 8 identical overlaps');return
        need(meta==json.loads((work/'smoke.json').read_bytes()),'smoke binding');bank.mkdir(mode=0o700)
        (bank/'ids.bin').write_bytes(ids);digest=hashlib.sha256();layers=[];n=0
        with (bank/'bank.bin').open('xb',buffering=0) as dst:
            for l in range(40):
                guard();layer=hashlib.sha256()
                for r in range(first,first+width):
                    convert(f,l,r)
                    if r>=55:equal(g,l,r);n+=1
                    layer.update(view);digest.update(view);need(dst.write(view)==DST,'short write')
                os.fdatasync(dst.fileno());layers.append(layer.hexdigest());print('layer',l,'overlap',n,layers[-1],flush=True)
    guard();need(n==1480 and (bank/'ids.bin').read_bytes()==ids and stamp(bank/'bank.bin')[2]==3000*DST,'bank geometry')
    need(sha(bank/'bank.bin')==digest.hexdigest(),'bank readback');guard()
    result=dict(**meta,rank=[first,first+width-1],ids=sha(bank/'ids.bin'),bank=digest.hexdigest(),layers=layers,bytes=3000*DST,overlap=n,overlap_bytes=n*DST,format='BFP4',gsq_opt=True)
    for name in ['bank.bin','ids.bin']:
        p=bank/name;p.chmod(0o400)
        with p.open('rb') as file:os.fsync(file.fileno())
    receipt=work/'manifest.json'
    with receipt.open('x') as fp:json.dump(result,fp,sort_keys=True);fp.flush();os.fsync(fp.fileno())
    sync_dir(bank);sync_dir(work);print('PASS T417',result['bank'],result['ids'],sha(receipt),flush=True)

if __name__=='__main__':
    os.umask(0o077);work.mkdir(exist_ok=True,mode=0o700);need(work.resolve()==work and work.stat().st_mode&0o777==0o700,'work')
    need(sys.argv[1:] in (['smoke'],['build']),'smoke|build');run(sys.argv[1]=='smoke')
