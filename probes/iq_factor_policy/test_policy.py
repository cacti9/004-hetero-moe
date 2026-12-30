"""Offline T120 regression; no imports outside Python stdlib and the local checker."""
from copy import deepcopy
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import policy as p

OUT=p.LAB/'.scratch/T120'
POS=NEG=0


def mock_elf(cpu, payload):
    # One synthetic, aligned RX segment. No real kernel, XIP conversion or toolchain.
    entry=p.TARGET[cpu][1]
    head=struct.pack('<16sHH5I6H',b'\x7fELF\1\1\1',2,243,1,entry,52,112,0,52,32,1,40,2,1)
    ph=struct.pack('<8I',1,96,entry,entry,len(payload),len(payload),5,16)
    return head+ph+bytes(12)+payload+bytes(80)


def fixture(run,rows):
    cache=run/'cache/tt-metal'
    def put(key, value):
        target=cache/key
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(value)
    bg={}
    for name in Path(__file__).with_name('background.txt').read_text().splitlines():
        data=('synthetic background '+name).encode()
        put(name,data)
        bg[name]=p.digest(data)
    handles=[71,5,39]
    images={}
    records=[]
    for i,(role,h,cpus) in enumerate(zip(p.ROLES,handles,p.CPUS)):
        source=p.SRC/(role+'.cpp')
        suffix=f'{role}/{1024+i+rows}/'
        base=p.PREFIX+suffix
        cta=[[2,512,2,320,2,4096],[2,1024,2,512],[16,rows]][i]
        records.append(dict(handle=h,source=str(source),full_name=suffix,cta=cta,text=[16]*len(cpus)))
        desc=p.descriptor(i==2)
        # Frozen expected payloads; do not silently bless generator drift.
        expected=('40c3618fe2207c3549b08b144a18157de0d0960ef28c84c080d84ab47cb566fa' if i==2 else
                  'fdf7d3ee5a13c83491d5bedd33ca465c7b83d8dbcbdc4e5af9d358b0bd3dcd92')
        p.need(p.digest(desc)==expected,'descriptor changed')
        put(base+'chlkc_descriptors.h',desc)
        main='void kernel_main();\n#include "'+str(source)+'"\n'
        if i==2:
            put(base+'defines_generated.h',b'#pragma once\n#define NOC_MODE 0\n')
            for stage in p.STAGES:
                put(base+'chlkc_'+stage+'.cpp',('#define TRISC_'+stage.upper()+'\n#include "defines_generated.h"\n'+main).encode())
        else:
            put(base+'kernel_includes.hpp',main.encode())
        images[h]=[]
        for j,cpu in enumerate(cpus):
            d=base+cpu+'/'
            obj=d+('trisck' if i==2 else cpu+'k')+'.o'
            exe=d+cpu+'.elf'
            payload=bytes([i*4+j+rows])*16
            raw=mock_elf(cpu,bytes(16))
            xip=mock_elf(cpu,payload)
            put(exe,raw);put(exe+'.xip.elf',xip)
            put(exe+'.dephash',p.link_deps(cpu))
            put(obj,b'\x7fELF\1\1\1'+bytes(9)+b'\1\0\xf3\0'+bytes(36))
            deps=['chlkc_descriptors.h']+(['chlkc_'+p.STAGES[j]+'.cpp','defines_generated.h'] if i==2 else ['kernel_includes.hpp'])
            paths=[source]+[cache/d/'..'/f for f in deps]
            put(obj+'.dephash',''.join(f'"{path}"\t99\n' for path in paths).encode())
            put(d+'.build_state',str(p.TARGET[cpu][0]).encode())
            put(exe+'.log',b'');put(obj+'.log',b'')
            images[h].append(dict(handle=h,full_name=suffix,cpu=cpu,elf=p.digest(raw),xip=p.digest(xip),packed=p.digest(payload)))
    return [run,rows,handles,dict(policy=p.policy(run,rows),build_key=p.BUILD,kernels=records),bg,images]


def reject(args, label):
    global NEG
    try:
        p.audit(*args)
    except (ValueError,OSError,KeyError,TypeError):
        NEG+=1
        print('reject',args[1],label)
        return
    raise AssertionError('accepted '+label)


def check(rows):
    global POS,NEG
    with TemporaryDirectory(dir=OUT) as tmp:
        run=Path(tmp)
        args=fixture(run,rows)
        inventory=p.audit(*args)
        p.need(len(inventory)==139,'inventory count')
        POS+=1
        print('accept',rows,len(inventory),'files')
        def change(label,keys,value):
            a=deepcopy(args)
            ref=a
            for k in keys[:-1]:
                ref=ref[k]
            ref[keys[-1]]=value
            reject(a,label)
        for k,v in args[3]['policy']['guards'].items():
            change(k,[3,'policy','guards',k],True if v is False else ['ASSERT'] if k=='disabled' else 'untrusted')
        change('false-like int',[3,'policy','guards','watcher'],0)
        for k,v in [('chip',1),('rows',9-rows),('cache_root','/wrong/'),('kernel_dir','/tmp')]:
            change(k,[3,'policy',k],v)
        change('build',[3,'build_key'],1)
        change('wrong rows',[1],9-rows)
        change('handles',[2],[5,71,39]);change('duplicate',[2],[5,5,39])
        change('no image evidence',[5],{})
        change('missing bg',[4],{})
        change('extra record',[3,'kernels'],args[3]['kernels']*2)
        for i,r in enumerate(args[3]['kernels']):
            for k,v in [('handle',7),('source',r['source']+'/../other'),('cta',[]),('text',[12]*len(r['text'])),
                        ('full_name',p.ROLES[i]+'/../'),('full_name',p.ROLES[i]+'/001/'),('full_name',p.ROLES[i]+'/18446744073709551616/')]:
                change(f'kernel {i} {k} {v}',[3,'kernels',i,k],v)
        for k in args[5][39][0]:
            change('image '+k,[5,39,0,k],5 if k=='handle' else 'wrong')
        cache=run/'cache/tt-metal'
        folders=[cache/p.PREFIX/k['full_name'] for k in args[3]['kernels']]
        reader,writer,compute=folders
        def mutate(label,f,fn):
            old=f.read_bytes()
            new=fn(old)
            p.need(old!=new,label+' mutation failed')
            f.write_bytes(new)
            reject(args,label)
            f.write_bytes(old)
        for folder in folders:
            mutate('stale descriptor',folder/'chlkc_descriptors.h',lambda x:x+b'\n#define X 1\n')
        for a,b in [(b'5,15,0,255',b'5,15,4,255'),(b'5,4,255',b'5,0,255'),(b'512,1024',b'512,512'),
                    (b'2,4,4',b'4,4,4'),(b'Fidelity>(4)',b'Fidelity>(3)'),
                    (b'APPROX = false',b'APPROX = true'),(b'DST_ACCUM_MODE = true',b'DST_ACCUM_MODE = false'),
                    (b'SyncHalf',b'SyncFull'),(b'512,320,4096',b'512,320,2048'),(b'5,6,0',b'5,6,5')]:
            mutate(str(a),compute/'chlkc_descriptors.h',lambda x:x.replace(a,b))
        mutate('stage alias',compute/'chlkc_math.cpp',lambda x:(compute/'chlkc_pack.cpp').read_bytes())
        mutate('unchecked isolate',compute/'chlkc_isolate_sfpu.cpp',lambda x:x+b'//x')
        mutate('reader source',reader/'kernel_includes.hpp',lambda x:(writer/'kernel_includes.hpp').read_bytes())
        mutate('define injection',compute/'defines_generated.h',lambda x:x+b'#define LLK_SAN_ENABLE\n')
        mutate('background drift',cache/next(iter(args[4])),lambda x:x+b'1')
        tri=compute/'trisc1'
        for name in ('.build_state','trisck.o','trisck.o.dephash','trisc1.elf.dephash','trisc1.elf','trisc1.elf.xip.elf'):
            mutate('empty '+name,tri/name,lambda x:b'')
        mutate('missing source dep',tri/'trisck.o.dephash',lambda x:x.split(b'\n',1)[1])
        mutate('cross role',tri/'trisc1.elf',lambda x:(reader/'ncrisc/ncrisc.elf').read_bytes())
        for name in ('trisc1.elf','trisc1.elf.xip.elf'):
            mutate('same size substitution '+name,tri/name,lambda x:x[:96]+b'!'+x[97:])
        # Even if updated file hashes are presented, malformed ELF and mismatched loaded bytes must fail.
        f=tri/'trisc1.elf.xip.elf'
        good=f.read_bytes()
        for offset in (0,4,5,16,18,24,28,40,44,52,56,60,64,68,72,76,80,96):
            bad=bytearray(good);bad[offset]^=1
            f.write_bytes(bad)
            change('XIP mutation '+str(offset),[5,39,1,'xip'],p.digest(bad))
        f.write_bytes(good)
        for extra in (compute.parent/'999',cache/'other',tri/'unused'):
            extra.mkdir();reject(args,'extra directory');extra.rmdir()
        f.unlink();reject(args,'absent ELF');f.write_bytes(good)
        f.rename(run/'copy')
        f.symlink_to(run/'copy');reject(args,'symlink');f.unlink()
        os.link(run/'copy',f);reject(args,'hard link');f.unlink()
        os.mkfifo(f);reject(args,'fifo');f.unlink()
        (run/'copy').rename(f)
        compute.rename(run/'moved');compute.symlink_to(run/'moved');reject(args,'aliased dir');compute.unlink();(run/'moved').rename(compute)
        obj=tri/'trisck.o'
        original=obj.read_bytes()
        obj.write_bytes(original+b'!')
        try:
            p.recheck(inventory,*args)
        except ValueError:
            print('reject',rows,'inventory drift')
            NEG+=1
        else:
            raise AssertionError('accepted postcheck drift')
        obj.write_bytes(original)
        p.recheck(inventory,*args)
        POS+=1
        print('accept',rows,'recheck')


if __name__=='__main__':
    p.need(OUT.resolve(strict=True)==OUT,'canonical scratch only')
    os.umask(0o077)
    for r in (1,8):
        check(r)
    print('accepted',POS,'rejected',NEG)
