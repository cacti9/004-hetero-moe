"""T326 tiny procfs fixture. Run under its own unshared user service cgroup."""
from pathlib import Path
import subprocess as sp
import sys
import time
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import ista_cache_pss as p


def denied(fn):
    try:fn()
    except RuntimeError:return
    raise RuntimeError('accepted invalid sample')


start=time.monotonic_ns()
cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::/')[1]
engine=Path(sys.executable).resolve()
with sp.Popen([str(engine),'-IB','-c','import sys;print(1,flush=True);sys.stdin.read(1)'],stdin=sp.PIPE,stdout=sp.PIPE) as child:
    try:
        assert child.stdout.readline()==b'1\n'
        birth=Path('/proc',str(child.pid),'stat').read_text().rsplit(')',1)[1].split()[19]
        rows=[]
        for row in [0,53,133,220,353,411]:
            p.observe(rows,child,birth,engine,cg,lambda:row*p.STRIDE)
        assert len(rows)==4
        assert min(p.bins(rows,start,time.monotonic_ns()))>0
        for b,exe,group in [(birth+'0',engine,cg),(birth,Path('/bin/false'),cg),(birth,engine,cg.parent)]:
            denied(lambda:p.live(child,b,exe,group))
        denied(lambda:p.observe(rows,child,birth,engine,cg,lambda:p.STRIDE))
        print('PASS: child identity / cgroup / procfs / monotone sizes / bins')
    finally:
        child.stdin.close();child.wait(timeout=3)
    denied(lambda:p.live(child,birth,engine,cg))
