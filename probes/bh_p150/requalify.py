"""T382 operator-confirmed 49:00.0 replug. Pin exact past journal; refuse any drift."""
from pathlib import Path
import subprocess as sp,hashlib,sys,os
here=Path(__file__).resolve().parent
out=here.parents[1]/'.scratch/T382/recheck'; expected='0c8113a8f2ad531fd188cd9bbd62a531ad0549d4d44ad025093a6d23875ec85e'
def verify():
    d=Path('/sys/class/tenstorrent/tenstorrent!0')
    if (d/'tt_serial').read_text().strip()!='0000040331924050' or (d/'device').resolve().name!='0000:49:00.0' or (d/'device/iommu_group').resolve().name!='26':raise RuntimeError('wrong endpoint')
    result=sp.run(['journalctl','-b','-k','--no-pager','--since','@1798249990','-g','(?i)AER:|NVRM: Xid|IOMMU.*fault|IO_PAGE_FAULT|AMD-Vi: Event|tenstorrent|pcieport|oom-kill|DMAR:.*fault|thunderbolt.*disconnect','-o','short-unix'],capture_output=True,check=True,timeout=6)
    if result.stderr or hashlib.sha256(result.stdout).hexdigest()!=expected:raise RuntimeError('journal drift')

def main():
    os.umask(0o077);verify();out.mkdir(exist_ok=True)
    path=here/'run.py';s=path.read_text()
    if hashlib.sha256(s.encode()).hexdigest()!='bf6095bfd9a1a45d7167a9e4ca154873008629d1a0cd0221abd2bcf7f354a49f':raise RuntimeError('T374 launcher drift')
    s=s[:s.index('    historic=')]+"    verify()\n"+s[s.index('    start=int(time.time())'):]
    s=s.replace('.scratch/T374/','.scratch/T382/recheck/').replace('        pre=check();','        verify(); pre=check();').replace("        emit('PASS')","        verify(); emit('PASS')")
    scope=dict(__file__=str(path),verify=verify);exec(compile(s,'T382-recheck','exec'),scope)
    scope['main'](['dma0']);scope['main'](['fulldma0'])
if __name__=='__main__':main()
