"""T326: matched child-PSS samples bracketed by progress of the open logits inode."""
import os
from pathlib import Path
import re
from statistics import median
from time import monotonic_ns

STRIDE=517120
LIMIT=415*STRIDE
BINS=((40,200),(210,375))


def need(ok,msg):
    if not ok:raise RuntimeError('PSS '+msg)


def parse(raw):
    need(0<len(raw)<=32768 and raw.endswith(b'\n'),'rollup size')
    lines=[s for s in raw.splitlines() if s.startswith(b'Pss:')]
    need(len(lines)==1,'rollup count')
    field=re.fullmatch(rb'Pss:[ \t]+([0-9]{1,12}) kB',lines[0])
    need(field and 0<int(field[1])<=82*2**20,'rollup value')
    return int(field[1])*1024


def live(proc,birth,engine,cg):
    pid=proc.pid;root=Path('/proc',str(pid))
    need(proc.poll() is None and (root/'stat').read_text().rsplit(')',1)[1].split()[19]==birth and
         (root/'exe').readlink()==engine and (root/'exe').samefile(engine),'identity')
    need((root/'cgroup').read_text().strip()=='0::/'+str(cg.relative_to('/sys/fs/cgroup')) and
         set(map(int,(cg/'cgroup.procs').read_text().split()))=={os.getpid(),pid},'scope')


def observe(samples,proc,birth,engine,cg,size):
    # This is a progress interval, not a claim that fwrite is synchronous with compute.
    before=size()
    need(0<=before<=LIMIT and (not samples or samples[-1][3]<=before),'length')
    if not 25*STRIDE<=before<=390*STRIDE:return
    need(len(samples)<200,'poll limit')
    live(proc,birth,engine,cg)
    lo=size(); start=monotonic_ns()
    with open(f'/proc/{proc.pid}/smaps_rollup','rb') as f:raw=f.read(32769)
    end=monotonic_ns(); hi=size()
    live(proc,birth,engine,cg)
    need(before<=lo<=hi<=LIMIT and 0<end-start<=10**9,'sample bracket')
    samples.append([start,end,lo,hi,parse(raw)])


def bins(samples,start,end):
    need(4<=len(samples)<=200,'observations')
    values=[[],[]]; t0=start; prev=0
    for a,b,lo,hi,pss in samples:
        need(all(type(v) is int for v in (a,b,lo,hi,pss)) and t0<a<b<end and b-a<=10**9 and
             prev<=lo<=hi<=LIMIT and 0<pss<=82*2**30 and pss%1024==0,'bound')
        for k,(low,high) in enumerate(BINS):
            if low*STRIDE<=lo<=hi<=high*STRIDE:values[k].append(pss)
        t0=b;prev=hi
    need(all(len(v)>=2 for v in values),'missing progress bin')
    return [median(v) for v in values]


def matched(runs,control,test):
    def pair(arm):
        result=[bins(r['memory'],r['start_ns'],r['end_ns']) for r in runs if r['arm']==arm]
        need(len(result)==2,'paired runs')
        return result
    diffs=[[x-y for x,y in zip(a,b,strict=True)] for a,b in zip(pair(control),pair(test),strict=True)]
    return dict(bin_relief_bytes=diffs,half_gib=[median(d)/2**30 for d in diffs])
