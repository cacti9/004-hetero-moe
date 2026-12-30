"""Rebuild T388 in T392 with per-budget disjoint home checks, then generate a single RAM run."""
import os,sys,shutil,hashlib,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent;lab=here.parents[1];base=lab/'.scratch';old=base/'T388';out=base/'T392'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def edit(p,*edits):
    v=p.read_text()
    for a,b in edits:
        if a not in v:raise ValueError(a)
        v=v.replace(a,b)
    if p.suffix=='.py':compile(v,str(p),'exec')
    p.write_text(v)
def prepare():
    sp.run(['sha256sum','-c','--quiet',old/'start.sha256'],check=True,cwd=lab)
    shutil.copytree(old/'src',out/'src',symlinks=True)
    for f in ('link.sh','global_peer.o'):shutil.copyfile(old/f,out/f)
    edit(out/'src/cmake/programs.cmake',('T388/global_peer.o','T392/global_peer.o'))
    edit(out/'src/src/core/expert_tier_ram.cpp',
      ('homes_.main!=30 || homes_.ram!=213 || homes_.file!=141 || !peers_.empty()', 'homes_.main<=0 || homes_.main>55 || homes_.ram+homes_.main<=55 || homes_.file<38 || homes_.main+homes_.ram+homes_.file!=384 || !peers_.empty()'),
      ('const int count=38-(l&1);','''const int count=38-(l&1), first=homes_.main, end=first+homes_.ram+count;
            if (n_main!=first || int(held.size())!=homes_.ram) {err="hot home totals"; return false;}'''),
      ('(r>=30 && r<55) || (r>=55+count && r<243+count)','(r>=first && r<55) || (r>=55+count && r<end)'),('!=(r<30)','!=(r<first)'),
      ('RAM_ranks=30:54,%d:%d\\n",l,n_main,held.size(),141-count,count,55+count,242+count','RAM_ranks=%d:54,%d:%d\\n",l,n_main,held.size(),homes_.file-count,count,first,55+count,end-1'))

def runner():
    src=base/'T389';sp.run(['sha256sum','-c','--quiet',src/'start.sha256'],check=True,cwd=lab)
    for f in ('run.py','workload.py','paired.py','engine_a_guard.py','requalify.py'):shutil.copyfile(src/f,out/f)
    # T388 hot-only identity verification avoids reading any legacy cold bank.
    s=(old/'serve.py').read_text().replace('basalt388','basalt392').replace('labserve388','labserve392').replace('T383/live','T392/live').replace('T388','T392')
    s=s.replace(digest(old/'bin/basalt'),digest(out/'bin/basalt'));s=s[:s.index("if __name__=='__main__':")]
    (out/'serve.py').write_text(s)
    edit(out/'paired.py',('T389','T392'),('ABEEBA','E'),("arm=='C'","arm=='E'"),('    record=dict(exposure=',r'''    homes=re.findall(r'BH homes L=(\d+) primary=30 ram=192 file=(\d+) card=(\d+) RAM_ranks=30:54,(\d+):(\d+)',text)
    need([list(map(int,x)) for x in homes]==[[l,124+l%2,38-l%2,93-l%2,259-l%2] for l in range(40)],'RAM homes')
    record=dict(exposure='''))
    with (out/'start.sha256').open('x') as f:
        for p in [*sorted(out.glob('*.py')),out/'bin/basalt',out/'src/src/core/expert_tier_ram.cpp',here/'home7.py']:
            print(digest(p),p.relative_to(lab),file=f)
if __name__=='__main__':
    os.umask(0o077);{'prepare':prepare,'runner':runner}[sys.argv[1]]()
