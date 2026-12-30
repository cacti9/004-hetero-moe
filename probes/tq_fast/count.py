"""Only valid for inspected single-face-loop SFPI objects; fail on drift."""
from pathlib import Path
import re
import hashlib
import json

if not __debug__:
    raise RuntimeError('assertions required')
ref = Path('.scratch/T058')
for role, data in json.loads((ref/'manifest.json').read_text())['roles'].items():
    for ext,key in [('tqpair','compressed'),('bfp2','expanded')]:
        assert hashlib.sha256((ref/f'{role}.{ext}').read_bytes()).hexdigest()==data[key]

print('object text rodata first last face tile loads stores gate Ginst/s us@800MHz')
for stem in ['s0t0','s0t1','s1t0','s1t1']:
    base = Path('.scratch/T064')/stem
    asm = base.with_suffix('.asm').read_text()
    size = base.with_suffix('.size').read_text()
    text = int(re.search(r'^\.text\s+(\d+)',size,re.M)[1])
    rodata = sum(map(int,re.findall(r'^\.rodata\S*\s+(\d+)',size,re.M)))
    insns = re.findall(r'^\s*([0-9a-f]+):\s+[0-9a-f]{8}\s+(\w+)(.*)$',asm,re.M)
    assert [int(a,16) for a,_,_ in insns]==list(range(0,text,4))
    ops = [op for _,op,_ in insns]
    assert set(ops)<=set('addi and andi bne lbu lui lw mul mv or ret sh2add slli snez srli sw'.split())
    assert ops.count('bne')==ops.count('ret')==1 and ops[-1]=='ret'
    last = ops.index('bne')
    first = int(re.search(r',([0-9a-f]+) <',insns[last][2])[1],16)//4
    face = ops[first:last+1]
    assert face.count('lbu')==56 and face.count('sw')==20
    walk = ops[:first]+face*4+ops[last+1:]
    gate = len(walk)*160
    print(stem,text,rodata,hex(first*4),hex(last*4),len(face),len(walk),walk.count('lbu')+walk.count('lw'),walk.count('sw'),gate,round(gate/162961,4),gate/800)
