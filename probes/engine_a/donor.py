"""T366 read-only compatibility gate. Local pack readers, fixed public row references."""
from contextlib import ExitStack, contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import random
import stat
import statistics
import struct
import subprocess as sp
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import official
from official import S,LAB,check,sha,pinned
sys.path.insert(0,str(LAB/'probes/fp4_layer_pack'))
import layer_pack as fmt

ROOT=S/'T366'
NAMES=('DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M','DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2')
PATHS=[S/t/(n+'.basalt') for t,n in zip(('T050','T042'),NAMES)]
HEAD=('07057654515adb6022dcbd9f1588b9ea8d44b17d320500a4184a711b7289ef4a','5d5a8d2e589445617e65b107bf990362279d5ad055d6ad976b6ed58497d3eebb')
FULL=('8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae','62ba6501ffaea903b00b5cd0ff85d67a793856a969cc2423c51b8d9518f57e75')
TENSOR='per_layer_token_embd.weight'
ROWS=768022850


def info(s):
    return {k:getattr(s,'st_'+k) for k in ('dev','ino','size','mode','uid','gid','nlink','ctime_ns','mtime_ns')}


@contextmanager
def hold():
    with ExitStack() as stack:
        for path in reversed(PATHS):
            lock=stack.enter_context((path.parent/'download.lock').open('rb'))
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        handles=[]; state=[]
        for p in PATHS:
            fd=os.open(p,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW); stack.callback(os.close,fd)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB); fcntl.fcntl(fd,fcntl.F_SETLEASE,fcntl.F_RDLCK)
            s=os.fstat(fd)
            check(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1 and s.st_uid==os.getuid(),'pack mode')
            handles.append(fd); state.append(info(s))
        def verify():
            for p,fd,old in zip(PATHS,handles,state,strict=True):
                check(info(p.lstat())==info(os.fstat(fd))==old and p.resolve()==p and fcntl.fcntl(fd,fcntl.F_GETLEASE)==fcntl.F_RDLCK,'pack identity')
        verify()
        yield handles,verify
        verify()


def source(fd,i):
    head=fmt.read(fd,0,fmt.HEAD)
    check(sha(head)==HEAD[i],'archived header')
    count,size=struct.unpack_from('<IQ',head,12)
    check(size==os.fstat(fd).st_size,'pack length')
    table={}; end=fmt.HEAD
    for j in range(count):
        tag,start,n,h,part,_=fmt.ENTRY.unpack_from(head,64+128*j)
        name=tag.rstrip(b'\0').decode()
        check(not part and name not in table and start==fmt.align(end) and 0<n<=size-start,'section safety')
        table[name]=(start,n,h); end=start+n
    check(end==size and table['meta'][1]<=8*2**20,'end')
    meta=fmt.read(fd,*table['meta'][:2]); check(sha(meta)==table['meta'][2].hex(),'metadata')
    m=json.loads(meta,object_pairs_hook=unique)
    check(m['name']==NAMES[i] and m['arch']=='deepseek41','checkpoint')
    e=m['engram']; width=(144,210)[i]
    check((e['type'],e['type_id'])==(('IQ4_NL',20),('Q6_K',14))[i] and e['row_bytes']==width and
          e['tensor']==TENSOR and e['section']=='engram' and e['row_values']==256 and e['rows']==ROWS and
          e['bytes']==table['engram'][1]==ROWS*width,'table format')
    check(m['tensors'][TENSOR]==dict(shape=[256,ROWS],section='engram',type=e['type'],type_id=e['type_id'],bytes=e['bytes'],offset=0),'tensor')
    return table,m


def unique(items):
    d=dict(items);check(len(d)==len(items),'duplicate meta');return d


def mapping(parents):
    (ta,a),(tb,b)=parents
    check(tuple(ta)==fmt.NAMES,'ISTA section order')
    for k in ('tokenizer.json','vocab.json','merges.txt','token_type.json'):
        check(ta['tokenizer/'+k]==tb['tokenizer/'+k],'tokenizer '+k)
    x,y=a['engram'],b['engram']; kv=a['gguf_kv']
    check(set(y)-set(x)=={'engram.vocab_size','engram.compressed_vocab_size'} and y['engram.vocab_size']==16000000 and y['engram.compressed_vocab_size']==99092,'extra donor constants')
    for k,v in x.items():
        if k not in ('type','type_id','row_bytes','bytes'): check(y[k]==v,'different row semantics '+k)
        if k.startswith('ple.') or k in ('engram.pad_token_id','embedding_length_per_layer_input'):
            check(kv['deepseek41.'+k]==v,'hash binding')
    for k,v in kv.items():
        if k.startswith(('tokenizer.ggml.','deepseek41.ple.','deepseek41.engram.')) and k!='tokenizer.ggml.clean_spaces':
            check(b['gguf_kv'][k]==v,'different mapping '+k)
    t=kv['deepseek41.engram.token_map']; widths=x['ple.head_vocab_sizes']; offsets=x['ple.head_offsets']
    check(len(t)==129280 and set(t)==set(range(99092)) and x['ple.layers']==[1,14] and x['ple.ngram_size']==4 and
          x['ple.heads_per_ngram']==8 and len(widths)==48 and len(x['ple.layer_multipliers'])==8 and
          x['engram.pad_token_id']==2 and sum(widths)==ROWS and sum(widths[:24])==384006168 and
          offsets==[sum(widths[:j]) for j in range(48)],'official geometry')
    return sha(fmt.canonical(t))


def iq(raw):
    values=[-127,-104,-83,-65,-49,-35,-22,-10,1,13,25,38,53,69,89,113]
    return [struct.unpack_from('<e',raw,z)[0]*values[(raw[z+2+j%16]>>(4*(j//16)))&15] for z in range(0,144,18) for j in range(32)]


def q6(raw):
    scales=struct.unpack_from('<16be',raw,192)
    out=[]
    for i in range(256):
        h,j=divmod(i,128)
        low=(raw[h*64+j%64]>>(4*(j//64)))&15
        high=(raw[128+h*32+j%32]>>(2*(j//32)))&3
        out.append(scales[16]*scales[i//16]*(low+16*high-32))
    return out


def reference(w,s):
    check(len(w)==256 and len(s)==8 and 255 not in s,'scale')
    out=[]
    for i,z in enumerate(w):
        v=z&127; check(v!=127,'NaN reference')
        val=math.ldexp(v,-9) if v<8 else math.ldexp(8+v%8,v//8-10)
        out.append(math.ldexp(-val if z>=128 else val,s[i//32]-127))
    return out


def errors(x,y):
    return (sum((a-b)**2 for a,b in zip(x,y,strict=True)),sum(a*a for a in x))


def rows(fds,parents):
    pinned('.scratch/T366/reference/ledger.json','bb00bf929d5e394f395a0b2905feaa7b28bc49e2e1cca68820e3de010846294d')
    pinned('.scratch/T366/row','0c72287da01e6e3a9e901634ebd40ae988a18efb0389f5f6fd427a5604f4cda6')
    refs={}
    for part in official.run():
        base=0 if part['layer']==1 else 384006168
        for j in range(32):
            refs[base+part['row']+j]=reference(part['weight'][j*256:(j+1)*256],part['scale'][j*8:(j+1)*8])
    check(len(refs)==192,'reference count')
    x=parents[0][1]['engram']; rng=random.Random(366); selection=set(refs)
    for lo,n in zip(x['ple.head_offsets'],x['ple.head_vocab_sizes'],strict=True):
        selection.update([lo,lo+n-1,*rng.sample(range(lo+1,lo+n-1),30)])
    batch=bytearray(); decoded=bytearray(); stats=[[],[],[]]
    for r in sorted(selection):
        u,v=[fmt.read(fd,t['engram'][0]+w*r,w) for fd,(t,_),w in zip(fds,parents,(144,210),strict=True)]
        batch.extend(u+v); one,two=iq(u),q6(v)
        decoded.extend(struct.pack('<512f',*one,*two))
        stats[0].append(errors(two,one))
        if r in refs:
            stats[1].append(errors(refs[r],one)); stats[2].append(errors(refs[r],two))
    native=sp.run([ROOT/'row'],input=batch,stdout=sp.PIPE,check=True,timeout=20).stdout
    check(native==decoded,'native row decoder mismatch')
    def summary(pairs):
        nz=[math.sqrt(e/q) for e,q in pairs if q>0]
        check(len(nz)==len(pairs),'zero or invalid row')
        return dict(n=len(pairs),pooled_relative_l2=math.sqrt(sum(v[0] for v in pairs)/sum(v[1] for v in pairs)),max_relative_l2=max(nz))
    table,old,new=map(summary,stats)
    print('alignment',table,'official stock',old,'official donor',new)
    check(table['max_relative_l2']<.30 and old['pooled_relative_l2']<.20 and new['pooled_relative_l2']<.08 and
          new['max_relative_l2']<.15 and new['pooled_relative_l2']<old['pooled_relative_l2'],'row/scale mismatch')
    return dict(paired=table,iq4_official=old,q6_official=new,decoded=sha(decoded),packed=sha(batch))


def gate(fds):
    parents=[source(fd,i) for i,fd in enumerate(fds)]
    m=mapping(parents)
    return parents,dict(mapping=m,rows=rows(fds,parents),parents=[info(os.fstat(fd)) for fd in fds])


if __name__=='__main__':
    with hold() as (fds,verify):
        parents,evidence=gate(fds); verify()
    print('verified mapping',evidence['mapping'],'rows',evidence['rows']['decoded'])
