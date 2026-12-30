"""Generate T388 card-0-only audit service from sealed Phase 5 checks."""
from pathlib import Path
import os,sys,json,hashlib,shutil
here=Path(__file__).resolve().parent;base=here.parents[1]/'.scratch';old=base/'T382';work=base/'T388';bank=base/'T384/fp4_hot'
sha='9ec73f278c7d29522f1ad94815cc108de8233eb17eca24e5e1664ed3613c0791'
prev='ca47edb61414d1607c565a19bcfd6833d1a523064dc2bedaec2292842be25baf'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def audit():
    os.umask(0o077);assert not list(work.glob('audit-*'))
    assert digest(old/'serve.py')=='7eb4e52175d5d3cb1ef28f8e38e205d26d5d046cdf8f804f62bbe2a5cc50fe92' and digest(work/'bin/basalt')==sha
    assert digest(bank/'manifest.json')==sys.argv[1];m=json.loads((bank/'manifest.json').read_bytes())
    assert m['hashes']['ids.bin']=='9fd134de5687205139b18d497f2c80d9d954dbb650724662b66089c191089b00' and m['experts']==1500
    for f in ('engine_a_guard.py','workload.py','requalify.py','run.py'):shutil.copyfile(old/f,work/f)
    s=(old/'serve.py').read_text().replace(prev,sha).replace('T382','T388').replace('basalt382','basalt388').replace('labserve382','labserve388').replace("work/'recheck/fulldma0.log'","lab/'.scratch/T382/recheck/fulldma0.log'").replace('T373/full','T384/fp4_hot').replace('free>32*','free>60*')
    s=s.replace('ba4f7354b8d8a636b77da2f0532b63f5d12b4dcc1d202ca58235c3d5e00cf1a2',m['hashes']['ids.bin']).replace('08789c67f0febc66a0a592141e47b65575b66957e6572fe40ccc0fb92b279ee2',m['hashes']['bank.bin'])
    s=s.replace('for layer in (0,39):','for layer in (0,19,20,39):').replace('        result.update(peer=dispatch,engine=sha,exact=exact)',r'''        homes=re.findall(r'BH homes L=(\d+) primary=30 ram=213 file=(\d+) card=(\d+) RAM_ranks=30:54,(\d+):(\d+)',text)
        need([list(map(int,row)) for row in homes]==[[l,103+l%2,38-l%2,93-l%2,280-l%2] for l in range(40)],'exclusive homes')
        exp,=re.findall(r'BH exposure hot=1 decode=(\d+)/(\d+) prefill=(\d+)/(\d+) cutoff=(\d+)',text)
        a0,n0,a1,n1,bypass=map(int,exp)
        need(0<a0<n0 and 0<a1<n1-bypass and bypass>0 and a0+a1==sum(int(x[2]) for x in dispatch),'route exposure')
        result.update(peer=dispatch,engine=sha,exact=exact,homes=homes,exposure=exp)''')
    compile(s,'serve.py','exec');(work/'serve.py').write_text(s)
if __name__=='__main__':audit()
