"""Generate a private 3-arm extension of the sealed T378 driver; leave T378 replay intact."""
from pathlib import Path
import os,shutil,hashlib,subprocess as sp
here=Path(__file__).resolve().parent; lab=here.parents[1]; root=lab/'.scratch/T379'
cutoff='67098178ebaa7d4563b42003ae166ab8705e03aa3c662910a4393fe187654c73'
split='599aafb2b04ab842a7486099884bc2e4322b75b794bb291b5112eee92161527b'
def adapt(path,*changes):
    s=path.read_text()
    for old,new,count in changes:
        if s.count(old)!=count: raise ValueError((path.name,old,s.count(old)))
        s=s.replace(old,new)
    compile(s,path.name,'exec');(root/path.name).write_text(s)

def main():
    os.umask(0o077);root.mkdir(exist_ok=True);os.chdir(lab)
    assert not (root/'live').exists()
    sp.run(['sha256sum','-c','.scratch/T378/start.sha256'],check=True)
    for f,h in [(lab/'scripts/engine_a_guard.py','fd37eeced0e41f7cf3c3ea09e567f0fa7c7d6658da512fa8fbad757f52307b32'),(here/'summarize.py','d170132ca00ce5999678672d28308b551a1eca80752b10bad581a7942ab9150e')]:
        assert hashlib.sha256(f.read_bytes()).hexdigest()==h
    for item in ['data','serve','assets','tools','docs','README.md','pyproject.toml','uv.lock','LICENSE','THIRD_PARTY_LICENSES','bin','linked.sha256']:
        src=lab/'.scratch'/('T377' if item in ('bin','linked.sha256') else 'T376')/item
        if src.is_dir():shutil.copytree(src,root/item,dirs_exist_ok=True)
        else:shutil.copyfile(src,root/item)
    sp.run(['sha256sum','-c','linked.sha256'],cwd=root,check=True)
    for f in ('run.py','workload.py'):shutil.copyfile(here/f,root/f)
    adapt(lab/'scripts/engine_a_guard.py',
          ('LAB=Path(__file__).resolve().parents[1]',"LAB=Path(__file__).resolve().parents[2]\nBUDGET='59.50'",1),
          ("opts['argv'][-1]='59.50'","opts['argv'][-1]=BUDGET",1),('int(59.5*2**30)','int(float(BUDGET)*2**30)',1),
          ("tier['ram']==213","tier['ram']==(192 if BUDGET=='53.50' else 213)",2),
          ("match('ctx=8192","match(f'ctx=8192",1),('resident-budget=59.50GiB','resident-budget={re.escape(BUDGET)}GiB',1))
    adapt(here/'serve.py',(split,cutoff,1),('.scratch/T376','.scratch/T379',1),('p150-basalt376','p150-basalt379',1),('labserve376','labserve379',1),('.scratch/T378/live','.scratch/T379/live',1))
    adapt(here/'paired.py',('T378','T379',2),('ABBA','ABCCBA',2),('root=w.folder/',"root=here/",1),
          ("if arm=='B':","if arm!='A':",2),("tier['ram']==213","tier['ram']==(192 if arm=='C' else 213)",1),
          ('            g.config.ENGINE=vanilla if',"            A.BUDGET='53.50' if arm=='C' else '59.50'\n            g.config.ENGINE=vanilla if",1),
          ("'forward' if i<2","'forward' if i<3",1))
    adapt(here/'summarize.py',('T378','T379',2),('four exits','six exits',1),('ABBA','ABCCBA',1),('root=w.folder/',"root=w.here/",1),('w.folder/\'start.sha256\'',"w.here/'start.sha256'",1),('i<2','i<3',1),('(0,3)','(0,5)',1), (split,cutoff,1), ("for arm in 'AB':","for arm in 'ABC':",1), ("w.here/'review.json'","w.lab/'probes/bh_p150/review4.json'",1))
    files=[here/'phase4a.py',*sorted(root.glob('*.py')),lab/'.scratch/T378/prompts.json',root/'bin/basalt']
    (root/'start.sha256').write_bytes(sp.check_output(['sha256sum',*(p.relative_to(lab) for p in files)]))
if __name__=='__main__':main()
