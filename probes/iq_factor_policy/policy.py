"""T120: offline evidence checker only. No live adapter, seal creation or dispatch.

The caller must supply independent trusted anchors. A T119 snapshot projection alone
is insufficient. See reports/iq-factor-policy.md for the trust boundary.
"""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import struct

LAB = Path(__file__).resolve().parents[2]
SRC = LAB / 'probes/iq_factor_diag/kernels'
TT = LAB.parents[1] / 'FROM-GITHUB/tenstorrent/tt-metal'
BUILD = 14748238596093287689
PREFIX = f'tt-metal-cache{BUILD}/kernels/'
ROLES = ('reader', 'writer', 'compute')
CPUS = (('ncrisc',), ('brisc',), ('trisc0','trisc1','trisc2'))
STAGES = ('unpack','math','pack','isolate_sfpu')
SOURCE = ('53f92ba99ca70681b4bfc045d1858968dcaa3f8d31f93bde1fd2a9d820cf2710',
          '9aa358180ff18e68e3cfad4721693a0c51d6ce9b6b8984caec8511d726904fe2',
          'c0de9a9c284349199b397ed99d8482f12b953685b64a1993f182ef02a366a5ea')
# Per-processor .build_state, entry, linker script and weakened firmware dependency IDs.
TARGET = {
    'brisc': (7179128003865534867,0x5010,11486645000224315352,7182197862748862018),
    'ncrisc': (6436050545381526964,0x6500,5491479590197171202,15123120143016009829),
    'trisc0': (16855761528438813843,0x6e90,6344950621231213895,7737433423851800553),
    'trisc1': (17632714273504103269,0x7650,638072066222280361,16984471638031189872),
    'trisc2': (2645072395801397788,0x8270,14040168390679436581,9952080742464674385),
}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(blob):
    return sha256(blob).hexdigest()


def uint(x, bits=64):
    return type(x) is int and 0 <= x < 1 << bits


def expect(actual, expected, field):
    # Python's implicit True == 1 is not acceptable in a policy.
    need(type(actual) is type(expected), field)
    if isinstance(expected, dict):
        need(actual.keys() == expected.keys(), field)
        for k in expected:
            expect(actual[k], expected[k], field + '.' + k)
    elif isinstance(expected, list):
        need(len(actual) == len(expected), field)
        for x, y in zip(actual, expected):
            expect(x, y, field)
    else:
        need(actual == expected, field)


def policy(run, rows):
    need(uint(rows) and rows in (1,8), 'rows')
    need(run.is_absolute() and run.resolve(strict=True) == run and run.is_dir(), 'run path')
    return dict(rows=rows, chip=0, kernel_dir=str(SRC), cache_root=str(run/'cache/tt-metal'/PREFIX)+'/',
                guards=dict(sanitizer=False, watcher=False, lightweight=False, llk_asserts=False,
                            linked_noc=False, watcher_hash='0'*13, sanitizer_hash='0'+'nullopt'*6, disabled=[]))


def descriptor(compute):
    """Reconstruct genfiles.cpp's entire guarded header, including repeated PACK array."""
    cond = '#if ' + ' || '.join('defined(UCK_CHLKC_'+s.upper()+')' for s in ('math','pack','unpack','isolate_sfpu'))
    lines = ['#pragma once','',cond,'#include "llk_defs.h"',
             f'constexpr ckernel::MathFidelity MATH_FIDELITY = static_cast<ckernel::MathFidelity>({4 if compute else 255});',
             'constexpr bool APPROX = '+('false' if compute else 'true')+';', '#endif','', '#if !defined(UCK_CHLKC_PACK)']
    def emit(name, default, active, typ='uint8_t'):
        v = [default]*64
        for i, x in zip((0,1,2,16,17), active, strict=True):
            v[i] = x
        lines.extend((f'constexpr {typ} {name}[64] = {{', '    '+','.join(map(str,v)), '};'))
    l1 = (5,15,0,5,0)
    emit('unpack_src_format',255,l1)
    emit('unpack_dst_format',255,(5,15,0,5,4) if compute else (5,15,5,5,5))
    for unit in ('unpack','pack'):
        if unit == 'pack':
            lines.extend(('#endif','','#if !defined(UCK_CHLKC_MATH) && !defined(UCK_CHLKC_UNPACK)'))
            emit('pack_src_format',255,(5,6,0,5,0) if compute else (5,6,5,5,5),'unsigned char')
            emit('pack_dst_format',255,l1,'unsigned char')
        for name, short, full in [('tile_num_faces',2,4),('partial_face',1,0),('tile_face_r_dim',8,16),
                                  ('narrow_tile',0,0),('tile_r_dim',8,32),('tile_c_dim',32,32),
                                  ('tile_size',512,1088),('num_faces_r_dim',1,2),('num_faces_c_dim',2,2)]:
            if name == 'tile_size':
                emit(unit+'_'+name,full,(512,320,4096,512,1024),'uint16_t')
            else:
                emit(unit+'_'+name,full,(short,full,full,short,short))
    lines.append('#if defined(UCK_CHLKC_PACK)')
    emit('unpack_src_format',255,l1)
    lines.extend(('#endif','#endif','',cond,'constexpr bool DST_ACCUM_MODE = '+('true' if compute else 'false')+';',
                  '#define DST_SYNC_MODE DstSync::SyncHalf','#endif',''))
    return '\n'.join(lines).encode()


def link_deps(cpu):
    _,_,ld,fw = TARGET[cpu]
    return (f'"{TT}/runtime/hw/toolchain/blackhole/kernel_{cpu}.ld"\t{ld}\n'
            f'"{TT}/tt_metal/pre-compiled/{BUILD}/{cpu}/{cpu}_weakened.elf"\t{fw}\n').encode()


def elf(blob, cpu, text):
    """Conservative ELF32 RISC-V contract, not a linker or general ELF validator."""
    need(len(blob) >= 52 and blob[:16] == b'\x7fELF\x01\x01\x01'+bytes(9),'ELF identity')
    typ,arch,ver,entry,ph,sh,flags,eh,ps,pn,ss,sn,si = struct.unpack_from('<HH5I6H',blob,16)
    need((typ,arch,ver,entry,ph,eh,ps,ss)==(2,243,1,TARGET[cpu][1],52,52,32,40), 'ELF target')
    need(1 <= pn <= 8 and ph+ps*pn <= sh and 0 < si < sn and sh+sn*ss == len(blob), 'ELF tables')
    segments = []
    last = ph+ps*pn
    for i in range(pn):
        kind,off,va,pa,n,mem,perm,align = struct.unpack_from('<8I',blob,ph+i*ps)
        need(off+n <= sh and kind in (1,0x70000003), 'ELF segment')
        if kind != 1:
            continue
        length = (n+3)&~3
        need(not ((off|va|pa)&3) and last <= off and off+length <= sh and n<=mem and
             max(va,pa)+mem <= 2**32 and align==16 and (va-off)%align==0, 'ELF bounds')
        if not segments:
            need(perm==5 and va==pa==entry and text==length and n>0, 'ELF text')
        else:
            need(perm==6 and pa==entry+text and va >= 0xffb00000, 'ELF data')
        segments.append(blob[off:off+length])
        last = off+length
    need(len(segments) in (1,2), 'ELF loads')
    return digest(b''.join(segments))


def regular(path):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size<=64*1024**2, 'file type/size '+str(path))
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        def key(s):
            return s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns
        need(key(st)==key(os.fstat(f.fileno())), 'file replaced')
        b=f.read(st.st_size+1)
        need(len(b)==st.st_size and key(st)==key(os.fstat(f.fileno())), 'file changed')
    return b


def inventory(cache, expected):
    """Validate exact directory membership too: reject empty stale variants and links."""
    children = {}
    for name in expected:
        p = Path(name)
        while p != Path('.'):
            children.setdefault(p.parent,set()).add(p.name)
            p = p.parent
    need(cache.resolve(strict=True)==cache,'cache path')
    for d,names in children.items():
        p=cache/d
        need(stat.S_ISDIR(p.lstat().st_mode) and p.resolve(strict=True)==p and
             set(os.listdir(p))==names, 'directory drift '+str(d))


def audit(run, rows, handles, snapshot, background, images):
    """Raise on failure. Return a snapshot to compare again before enqueue and postflight.

    handles: retained factory order. snapshot: trusted T119 projection after verify().
    background: separately anchored CQ/PCH inventory. images: independent per-handle
    records (original ELF hash, XIP file hash, loaded packed span hash), processor order.
    No missing-evidence or learn mode. All inputs are in-process, not JSON parsing.
    """
    expected=policy(run,rows)
    need(set(snapshot)=={'policy','build_key','kernels'},'snapshot fields')
    expect(snapshot['policy'],expected,'policy')
    expect(snapshot['build_key'],BUILD,'build key')
    need(type(handles) is list and len(handles)==3 and all(uint(h,32) for h in handles)
         and len(set(handles))==3, 'handles')
    need(type(images) is dict and all(uint(h,32) for h in images) and set(images)==set(handles),'image handles')
    kernels=snapshot['kernels']
    need(type(kernels) is list and len(kernels)==3,'kernel count')
    need(type(background) is dict and len(background)==89 and all(type(k) is str and '\n' not in k for k in background)
         and digest('\n'.join(sorted(background)).encode())=='a37ca6a473e5eaaa279de615b1166b119f47bf13a7b2d3589e369da7bb39a116', 'background paths')
    cache=run/'cache/tt-metal'
    files=set(background)
    fixed={}
    binaries=[]
    for i,(role,cpus,k,h) in enumerate(zip(ROLES,CPUS,kernels,handles)):
        source=SRC/(role+'.cpp')
        need(source.resolve(strict=True)==source and digest(regular(source))==SOURCE[i],'source pin')
        suffix=k['full_name']
        need(type(suffix) is str and re.fullmatch(role+r'/(0|[1-9][0-9]{0,19})/',suffix) and
             uint(int(suffix.split('/')[1])), 'full name')
        cta=([2,512,2,320,2,4096],[2,1024,2,512],[16,rows])[i]
        sizes=k['text']
        need(type(sizes) is list and len(sizes)==len(cpus) and all(uint(n,32) and n>0 for n in sizes),'text sizes')
        expect(k,dict(handle=h,source=str(source),full_name=suffix,cta=cta,text=sizes),'kernel '+role)
        need(type(images[h]) is list and len(images[h])==len(cpus),'images')
        base=PREFIX+suffix
        fixed[base+'chlkc_descriptors.h']=descriptor(i==2)
        tail=f'void kernel_main();\n#include "{source}"\n'.encode()
        if i==2:
            fixed[base+'defines_generated.h']=b'#pragma once\n#define NOC_MODE 0\n'
            for s in STAGES:
                fixed[base+'chlkc_'+s+'.cpp']=f'#define TRISC_{s.upper()}\n#include "defines_generated.h"\n'.encode()+tail
        else:
            fixed[base+'kernel_includes.hpp']=tail
        for j,cpu in enumerate(cpus):
            d=base+cpu+'/'
            obj=d+('trisck' if i==2 else cpu+'k')+'.o'
            exe=d+cpu+'.elf'
            fixed[d+'.build_state']=str(TARGET[cpu][0]).encode()
            fixed[exe+'.dephash']=link_deps(cpu)
            fixed[exe+'.log']=fixed[obj+'.log']=b''
            files.update([obj,obj+'.dephash',exe,exe+'.xip.elf'])
            wrapper='chlkc_'+STAGES[j]+'.cpp' if i==2 else 'kernel_includes.hpp'
            deps={str(source),str(cache/base/wrapper),str(cache/base/'chlkc_descriptors.h')}
            if i==2:
                deps.add(str(cache/base/'defines_generated.h'))
            binaries.append((obj,exe,cpu,sizes[j],deps,images[h][j],h,suffix))
    files.update(fixed)
    inventory(cache,files)
    hashes={}
    data={}
    for name in sorted(files):
        blob=regular(cache/name)
        hashes[name]=digest(blob)
        if name in background:
            expect(hashes[name],background[name],'background '+name)
        elif name in fixed:
            need(blob==fixed[name],'generated artifact '+name)
        else:
            need(len(blob)<=4*1024**2,'large application file')
            data[name]=blob
    for obj,exe,cpu,n,deps,image,h,suffix in binaries:
        need(data[obj].startswith(b'\x7fELF\x01\x01\x01'+bytes(9)+b'\x01\x00\xf3\x00'), 'object')
        seen=set()
        for line in data[obj+'.dephash'].decode('utf8').splitlines():
            rec=re.fullmatch(r'"(/[^"\x00]+)"\t([0-9]{1,20})',line)
            need(rec and uint(int(rec[2])), 'dependency syntax')
            p=os.path.normpath(rec[1])
            need(p in deps or p.startswith(str(TT)+'/'), 'unexpected dependency')
            seen.add(p)
        need(deps<=seen, 'missing dependency')
        xip=exe+'.xip.elf'
        elf(data[exe],cpu,n)
        loaded=elf(data[xip],cpu,n)
        headers=52+32*struct.unpack_from('<H',data[exe],44)[0]
        need(len(data[exe])==len(data[xip]) and data[exe][:headers]==data[xip][:headers], 'XIP headers')
        expect(image,dict(handle=h,full_name=suffix,cpu=cpu,elf=hashes[exe],xip=hashes[xip],packed=loaded),'binary binding')
    return hashes


def recheck(previous, *args):
    """Require identical full inventory, including otherwise variable intermediates."""
    expect(audit(*args),previous,'inventory')
