"""Count only the inspected, single-loop, generic RISC-V objects."""
from collections import Counter
from pathlib import Path
import re

assert __debug__
for name,trip,start,end in [('BFP',16,0x194,0x39c),('BF',32,0x28,0x154),('DIRECT',16,0xbc,0x2e8)]:
    asm = Path(f'.scratch/T139/{name}.asm').read_text()
    lines = re.findall(r'^\s*([0-9a-f]+):\s+[0-9a-f]{8}\s+([\w.]+)(.*)$',asm,re.M)
    assert [int(a,16) for a,_,_ in lines]==list(range(0,len(lines)*4,4))
    assert [(int(a,16),op) for a,op,args in lines if op.startswith(('b','j'))]==[(end,'bne')]
    assert f'0x{start:x} <' in lines[end//4][2]
    counts = Counter()
    for a,op,args in lines:
        counts[op] += trip if start<=int(a,16)<=end else 1
    assert counts['ret']==1
    n = sum(counts.values())
    reads = sum(counts[x] for x in ['lw','lbu','lhu','lh','lb'])
    writes = sum(counts[x] for x in ['sw','sh','sb'])
    print(name,'text',len(lines)*4,'inst',n,'loads',reads,'stores',writes,'gate',160*n,'down',72*n,'serial',464*n,dict(counts))
