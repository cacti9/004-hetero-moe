"""Offline T272 guard test. Only read-map a page, never execute the private engine."""
import mmap
import os
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import down32_guard as d


def reject(fn):
    try:fn()
    except RuntimeError:return
    raise AssertionError('negative test accepted')


def main():
    d.identity()
    pid=os.getpid()
    reject(lambda:d.engine_mount(pid)) # real process is Python, not Basalt
    exe=Path('/proc',str(pid),'exe'); original=Path.stat
    def stat(p,*a,**kw):return original(d.ENGINE if p==exe else p,*a,**kw)
    with patch.object(Path,'readlink',return_value=d.ENGINE),patch.object(Path,'stat',stat):
        dev=d.engine_mount(pid) # real fd, mountinfo and device; simulated /proc/pid/exe only
    assert dev==(0,47)
    with d.ENGINE.open('rb') as fh,mmap.mmap(fh.fileno(),4096,prot=mmap.PROT_READ) as page:
        rows=[line.split(None,5) for line in Path('/proc/self/maps').read_text().splitlines()]
        engine,=[f for f in rows if f[-1]==str(d.ENGINE)]
        d.mapping_identity(d.ENGINE,engine,dev)
        reject(lambda:d.mapping_identity(d.ENGINE,engine,(0,48)))
        bad=engine.copy();bad[4]='10511327';reject(lambda:d.mapping_identity(d.ENGINE,bad,dev))
        libs=[f for f in rows if len(f)==6 and 'x' in f[1] and f[-1].startswith('/usr/lib/')]
        assert libs
        for f in libs:
            p=Path(f[-1]);d.mapping_identity(p,f,dev)
            bad=f.copy();bad[3]='00:2f';reject(lambda:d.mapping_identity(p,bad,dev))
    print('Btrfs read-only page and',len(libs),'system mappings checked; wrong executable, device and inode rejected')

if __name__=='__main__':main()
