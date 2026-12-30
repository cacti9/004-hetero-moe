"""T384: verify download receipts, independent FP4 coordinates vs T050, pack and seal."""
import os,sys,ctypes as ct,hashlib,struct,subprocess as sp,json,tempfile,fcntl
from pathlib import Path
import numpy as np
import hot_source as h, bank
from hot_source import check,keys,root,out,sha

def digest(p):
    with p.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()

def alignment():
    with tempfile.TemporaryDirectory(dir=out) as tmp,bank.PACK.open('rb') as iq,(out/'source.bin').open('rb') as fp:
        fcntl.flock(iq,fcntl.LOCK_SH|fcntl.LOCK_NB);fd=iq.fileno();before=bank.stamp(fd);layout,*_=bank.layout(fd)
        gg=bank.B/'src/kernels/cpu/ggml';flags=['-O3','-fPIC','-I'+str(bank.B/'include')]
        obj=Path(tmp)/'gl.o';lib=Path(tmp)/'gl.so'
        sp.run(['gcc',*flags,'-c',gg/'ggml_quants.c','-o',obj],check=True)
        sp.run(['g++',*flags,'-shared','-o',lib,obj,'-x','c++','-'],input=b'''#include "basalt/ggml/ggml.h"
extern "C" size_t decode(int t,int n,int k,const char* p,float* out) {
 auto type=ggml_type(t);ggml_get_type_traits(type)->to_float(p,out,n*k); return n*ggml_row_size(type,k);
}''',check=True)
        f=ct.CDLL(str(lib)).decode;f.argtypes=[ct.c_int]*3+[ct.c_char_p,ct.c_void_p];f.restype=ct.c_size_t
        results=[]
        for j in (0,713,750,1463):
            l,e=keys[j];g,d,base,size=layout[l];pos=0;fp.seek(j*h.SIZE)
            check(keys[j+1][0]==l,'control')
            blobs=[os.pread(fd,size,base+size*a) for a in [e,keys[j+1][1]]]
            for i,(t,n,k) in enumerate(((g,2304,5120),(g,2304,5120),(d,5120,2304))):
                check(t in (16,17,19,22,29),'IQ type');raw=np.frombuffer(fp.read(n*k//2),np.uint8);sc=np.frombuffer(fp.read(n*k//32),np.uint8)
                check(0<sc.min() and sc.max()<255,'scale');lut=np.array([0,.5,1,1.5,2,3,4,6],np.float32);lut=np.r_[lut,-lut]
                w=np.empty(n*k,'f');w[::2]=lut[raw%16];w[1::2]=lut[raw>>4];w.reshape(-1,32)[:]*=np.exp2(sc.astype('f')[:,None]-127)
                w/=np.linalg.norm(w);y=np.empty_like(w);scores=[]
                for blob in blobs:
                    stride=f(t,n,k,blob[pos:],y.ctypes.data);scores.append(float((w@y)/np.linalg.norm(y)))
                check(scores[0]>.45 and abs(scores[1])<.2,'coordinate alignment');pos+=stride
                results.append(dict(layer=l,expert=e,projection=('gate','up','down')[i],iq=t,cos=scores));print(results[-1],flush=True)
            check(pos==size and fp.tell()==(j+1)*h.SIZE,'record length')
        check(bank.stamp(fd)==before,'IQ changed');return results

def main():
    os.umask(0o077);h.space(31*2**30);log=(out/'pull.log').read_text().splitlines();last=log[-1].split();check(last[0]=='COMPLETE','incomplete')
    check(digest(out/'plan.json')=='09fa7ab7e89a27149be697a647c68a5a195d19e8eb56cb40ea1fb92fa79fc12a' and (root/'ids.bin').read_bytes()==h.ids,'source plan')
    events=list(map(json.loads,(out/'ranges.jsonl').read_text().splitlines()));received={tuple(x['received']):x['sha'] for x in events if 'received' in x};saved={tuple(x['saved']):x['sha'] for x in events if 'saved' in x}
    jobs=json.loads((out/'plan.json').read_text())['jobs'];check(len(saved)==len(jobs)==2720,'ledger')
    with (out/'source.bin').open('rb') as src:
        for i,a,n,parts in jobs:
            data=b''.join(os.pread(src.fileno(),count,offset) for offset,count in parts)
            check(len(data)==n and sha(data)==saved[i,a,n] and (i==3 or saved[i,a,n]==received[i,a,n]),'receipt mismatch')
        check(hashlib.file_digest(src,'sha256').hexdigest()==last[1],'ordered hash')
    results=alignment();exe=h.base/'T385/hot_pack';dst=root/'bank.bin';h.space(31*2**30)
    sp.run([exe,out/'source.bin',dst],check=True);check(dst.stat().st_size==29859840000 and (dst.stat().st_mode&0o777)==0o600,'bank')
    manifest=dict(revision=h.REV,profile_rank_start=55,layer_counts=[38,37]*20,experts=1500,align=results,gsq_opt=True,format='BFP4',transport_reserved=int(last[2]),source=last[1],hashes={p.name:digest(p) for p in (out/'ranges.jsonl',out/'plan.json',exe,root/'ids.bin',dst)})
    with (root/'manifest.json').open('x') as fp:json.dump(manifest,fp)
    print('SEALED',manifest['hashes'],digest(root/'manifest.json'))
if __name__=='__main__': main()
