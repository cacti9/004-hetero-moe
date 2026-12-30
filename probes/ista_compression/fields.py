"""T280. Held-out static code lengths for *reversible* packed IQ symbols, not a codec."""
from contextlib import ExitStack
import fcntl
import math
import os
import json
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import LAB,g,authenticated,leases,check,BLOCKS,SIZE


def split(a,fmt):
    # Keep the exact integer fields, including the 16-bit representation of d.
    check(a.dtype==np.uint8 and a.ndim==2 and a.shape[1]==SIZE[fmt],'shape')
    n=len(a)
    def words(x,w=2):return x.copy().view('<u'+str(w)).astype(np.uint32)
    def parts(x,num,bits):return ((x[:,:,None]>>(np.arange(num,dtype=np.uint32)*bits))&((1<<bits)-1)).reshape(n,-1)
    grid=sign=sc=shift=None
    if fmt!=29:d=words(a[:,:2])
    if fmt==19:
        h=words(a[:,34:]);sc=(h>>12)&7;shift=h>>15
        grid=a[:,2:34]+(parts(h,4,3)<<8)
    elif fmt==29:
        h=parts(a[:,32:48],2,4);grid=a[:,:32]+((h&7)<<8);shift=h>>3
        s=words(a[:,48:]);sc=parts(s,4,3)
        d=np.bitwise_or.reduce((s>>12)<<(np.arange(4,dtype=np.uint32)*4),axis=1,keepdims=True)
    elif fmt==16:
        b=words(a[:,2:],4);grid=b[:,::2].copy().view('u1');h=b[:,1::2];sign=parts(h,4,7);sc=h>>28
    elif fmt==17:
        q=words(a[:,2:66]);grid=q&511;sign=q>>9;sc=parts(a[:,66:],2,4)
    elif fmt==22:
        grid=a[:,2:34]+(parts(a[:,66:74],4,2)<<8);sign=a[:,34:66];sc=parts(a[:,74:],2,4)
    return d,sc,grid,shift,sign


def join(fields,fmt):
    d,sc,grid,shift,sign=fields;n=len(d)
    def merge(x,num,bits):
        return np.bitwise_or.reduce(x.reshape(n,-1,num)<<(np.arange(num,dtype=np.uint32)*bits),axis=-1)
    def bytes_(x,w=1):return np.ascontiguousarray(x,dtype='<u'+str(w)).view('u1').reshape(n,-1)
    if fmt==19:seq=[bytes_(d,2),bytes_(grid),bytes_(merge(grid>>8,4,3)|(sc<<12)|(shift<<15),2)]
    elif fmt==29:
        h=(grid>>8)|(shift<<3);dh=(d>>(4*np.arange(4,dtype=np.uint32)))&15
        seq=[bytes_(grid),bytes_(merge(h,2,4)),bytes_(merge(sc,4,3)|(dh<<12),2)]
    elif fmt==16:
        body=np.empty((n,8,8),dtype=np.uint8);body[:,:,:4]=grid.reshape(n,8,4)
        body[:,:,4:]=bytes_(merge(sign,4,7)|(sc<<28),4).reshape(n,8,4)
        seq=[bytes_(d,2),body.reshape(n,-1)]
    elif fmt==17:seq=[bytes_(d,2),bytes_(grid|(sign<<9),2),bytes_(merge(sc,2,4))]
    elif fmt==22:seq=[bytes_(d,2),bytes_(grid),bytes_(sign),bytes_(merge(grid>>8,4,2)),bytes_(merge(sc,2,4))]
    return np.concatenate(seq,axis=1)


def stats(a,fmt):
    fields=split(a,fmt)
    check(np.array_equal(a,join(fields,fmt)),'not reversible')
    d,sc,grid,shift,sign=fields
    levels=8 if fmt in (19,29) else 16
    alphabet={19:2048,29:2048,16:256,17:512,22:1024}[fmt]
    rows={};bits=0
    def hist(k,x,size):
        nonlocal bits
        h=np.bincount(x.ravel(),minlength=size)
        check(len(h)==size,'bad symbol')
        bits+=x.size*(size.bit_length()-1)
        rows[k]=h[None,:]
    hist('lo',d&255,256);hist('hi',d>>8,256);hist('sc',sc,levels)
    ctx=np.repeat(sc,32//sc.shape[1],axis=1)
    if shift is not None:
        hist('shift',shift,2)
        ctx=ctx*2+np.repeat(shift,32//shift.shape[1],axis=1);levels*=2
    else:hist('sign',sign,256 if fmt==22 else 128)
    hist('grid',grid,alphabet)
    check(bits==8*a.size,'bit count')
    rows['cond']=np.bincount((ctx*alphabet+grid).ravel(),minlength=levels*alphabet).reshape(levels,alphabet)
    check(np.array_equal(rows['cond'].sum(axis=0),rows['grid'][0]),'histogram')
    return rows


def estimate(train,target,conditional):
    length={};charge=0
    for k,h in train.items():
        if k==('grid' if conditional else 'cond'):continue
        costs=np.log2((h.sum(axis=1,keepdims=True)+.5*h.shape[1])/(h+.5))
        length[k]=float((target[k]*costs).sum());charge+=h.size*4
    return length,charge


def test():
    rng=np.random.default_rng(892)
    for fmt,w in SIZE.items():
        for a in (np.zeros((17,w),'u1'),np.full((17,w),255,'u1'),rng.integers(256,size=(1234,w),dtype='u1')):
            hist=stats(a,fmt)
            for c in (False,True):
                ll,_=estimate({k:np.zeros_like(v) for k,v in hist.items()},hist,c)
                check(sum(ll.values())==8*a.size,'uniform code cost')
    check(estimate({'grid':np.array([[3,0]])},{'grid':np.array([[0,1]])},False)[0]['grid']==3,'smoothing')


def run():
    pack=g.config.PACK;out=[]
    with ExitStack() as stack:
        for task,mode in [('T042',fcntl.LOCK_EX),('T050',fcntl.LOCK_SH)]:
            lock=stack.enter_context((LAB/'.scratch'/task/'download.lock').open('rb'))
            fcntl.flock(lock,mode|fcntl.LOCK_NB)
        held=stack.enter_context(leases((pack,)))
        fh=stack.enter_context(pack.open('rb'));fd=fh.fileno()
        check(os.path.samestat(os.fstat(fd),pack.lstat()),'pack binding')
        rows=authenticated(fd)
        for layer,gu,down,base,length in rows:
            for expert in (0,191,287):
                held();g.pack_id();raw=os.pread(fd,length,base+length*expert)
                check(len(raw)==length,'read')
                cur=[];off=0
                for fmt in (gu,gu,down):
                    w=SIZE[fmt];cur.append(stats(np.frombuffer(raw,'u1',BLOCKS*w,off).reshape(BLOCKS,w),fmt));off+=w*BLOCKS
                check(off==length,'extent')
                if not expert:train=cur;continue
                for mode in ('marginal','conditional'):
                    estimates=[estimate(h,t,mode=='conditional') for h,t in zip(train,cur,strict=True)]
                    size=math.ceil(sum(sum(r.values()) for r,_ in estimates)/8)+64
                    allocated=((min(length,size)+4095)//4096)*4096+64
                    out.append(dict(layer=layer,expert=expert,mode=mode,length=length,bytes=size,allocated=allocated,
                                    tables=sum(b for _,b in estimates),fields=[r for r,_ in estimates],types=[gu,gu,down]))
        check(rows==authenticated(fd),'continuity');held()
    return out


def summary(out):
    for e in (191,287):
        for m in ('marginal','conditional'):
            rows=[r for r in out if r['expert']==e and r['mode']==m]
            n=sum(r['length'] for r in rows);a=sum(r['allocated'] for r in rows);tables=sum(r['tables'] for r in rows)
            check(n==299151360 and len(rows)==40,'cohort')
            gain=((n-a)*217-tables)/2**30
            print(e,m,'allocated',a,'savings % before tables',100*(n-a)/n,'tables',tables,'GiB net',gain,'passes',gain>=4.068)
            for fmt,size in SIZE.items():
                bits=[sum(fields.values()) for r in rows for typ,fields in zip(r['types'],r['fields'],strict=True) if typ==fmt]
                print(fmt,len(bits),'ideal savings %',100*(1-sum(bits)/(8*len(bits)*BLOCKS*size)))


if __name__=='__main__':
    test()
    if sys.argv[1:]==['--test']:print('exact field inversion and code length fixtures passed')
    elif sys.argv[1:]==['--screen']:
        target=LAB/'.scratch/T280/lengths.json';check(not target.exists() and not target.is_symlink(),'fresh output')
        out=run();summary(out)
        with target.open('x') as f:json.dump(out,f,sort_keys=True)
    else:raise SystemExit('choose --screen or --test')
