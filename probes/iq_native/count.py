"""Only applies to inspected SFPI 8.5 slab.o; nonzero-d dynamic path."""
from collections import Counter
from pathlib import Path
import re

text = Path('.scratch/T093/slab.asm').read_text()
insns = [(int(a,16),op,operands) for a,op,operands in re.findall(
    r'^\s*([0-9a-f]+):\s+[0-9a-f]{8}\s+([\w.]+)(.*)$',text,re.M)]
assert __debug__ and [a for a,_,_ in insns] == list(range(0,1268,4))
assert [(a,op,args.split(',')[-1].split()[0]) for a,op,args in insns if op.startswith(('b','j'))] == [
    (0xd8,'beqz','100'),(0x128,'beqz','150'),(0x184,'beqz','1ac'),
    (0x4a8,'bne','6c'),(0x4b8,'bne','60')]
counts = Counter()
for a,op,args in insns:
    # 8 groups x 32 columns. No forward branch taken for finite nonzero d.
    counts[op] += 256 if 0x6c <= a <= 0x4a8 else (8 if 0x60 <= a <= 0x4b8 else 1)
assert counts['ret']==1 and counts['sh']==256*35
print(dict(counts))
for name,num in [('slab',1),('gate/up owner',20),('down owner',9),('serial critical path',58),('expert',4320)]:
    print(name,sum(counts.values())*num)
