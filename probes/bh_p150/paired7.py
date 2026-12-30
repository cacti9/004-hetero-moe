"""Generate matched T395 speed or quality starts from locked T389/T391 request clients."""
import os,sys,shutil,json,subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from home7 import base,lab,here,edit,digest
src=base/'T394'
def generate(label,pin):
    assert __debug__ and label in ('speed','quality')
    qa=label=='quality';target='T395'+('q' if qa else 's');out=base/target;old='T391' if qa else 'T389';prior=base/old
    sp.run(['sha256sum','-c','--quiet',src/'start.sha256',prior/'start.sha256'],cwd=lab,check=True)
    if qa:sp.run(['sha256sum','-c','--quiet',base/'T390/freeze.sha256'],cwd=lab,check=True)
    audit,=[p for p in src.glob('audit-*/complete.json') if digest(p)==pin];tier=json.loads(audit.read_bytes())['log']['tier'];print('Locked tier',tier)
    out.mkdir(mode=0o700)
    for p in src.glob('*.py'):shutil.copyfile(p,out/p.name)
    for f in ('paired.py','workload.py'):shutil.copyfile(prior/f,out/f)
    edit(out/'serve.py',('basalt394','basalt'+target[1:]),('labserve394','labserve'+target[1:]),('T383/live',target+'/live'),('40min','120min' if qa else '60min'))
    p=out/'paired.py';s=p.read_text().replace(old,target).replace('ABE' if qa else 'ABEEBA','AE' if qa else 'AEEA').replace('i<3','i<2')
    s=s[:s.index('        need(b.pilot.digest(Path(')]+f"        need(b.pilot.digest(Path({str(audit)!r}))=={pin!r},'IQ2 merge gate')\n"+s[s.index('        w.load();b.launch(True)'):]
    p.write_text(s)
    edit(p,("b.bank if arm=='E' else b.cold",'b.bank'),("need(tier['ram']==(192 if arm=='C' else 213),'RAM')",f"need(tier=={tier!r},'T394 geometry')"),('    record=dict(exposure=', '''        A.guard7.homes(text,tier)
    need(all(h['primary']==tier['primary'] for h in stats['attachments']),'GPU primary drift')
    record=dict(exposure='''))
    with (out/'start.sha256').open('x') as f:
        for p in [*sorted(out.glob('*.py')),here/'paired7.py',src/'bin/basalt',audit,src/'start.sha256',prior/'start.sha256']:
            print(digest(p),p.relative_to(lab),file=f)
    sys.path.insert(0,str(out));import paired as runner
    plan=runner.w.load();assert len(plan['rows'])==(48 if qa else 17);print(target,runner.w.PIN,runner.b.unit,runner.b.exe)
    runner.b.check();runner.b.hw.check()
if __name__=='__main__':
    os.umask(0o077);generate(*sys.argv[1:])
