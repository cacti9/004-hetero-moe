"""Read-only static constants and logical transfer ledger. No TT code execution."""
from pathlib import Path
import re

lab = Path(__file__).resolve().parents[2]
tt = lab.parent.parent / 'FROM-GITHUB/tenstorrent/tt-metal/tt_metal'
params = (tt/'hw/inc/internal/tt-1xx/blackhole/noc/noc_parameters.h').read_text()
for name, value in [('DRAM_READ',64), ('DRAM_WRITE',16), ('L1_READ',16), ('L1_WRITE',16)]:
    assert re.findall(rf'^#define NOC_{name}_ALIGNMENT_BYTES (\d+)$',params,re.M)==[str(value)]
print('Blackhole: DRAM R/W 64/16 B, L1 R/W 16/16 B')
# Independent count: every projection owner reads two pages per K tile.
reads=(4*72*160 + 2*160*72)*(512+1088) + 144*2*512
fixed=reads+288*512+144*512
assert fixed+320*512==111_124_480
print('a+b Y_pages Y_bytes host_B kernel_DRAM_B allocations_B fewer_host_B')
for s in range(2,17):
    pages=160*s
    y=pages*64
    host=81920+y
    alloc=6*11520*1088+6*72*512+host
    assert y==s*5120*2 and 245760-host==111124480-(fixed+y)==75669504-alloc
    print(s,pages,y,host,fixed+y,alloc,245760-host)
