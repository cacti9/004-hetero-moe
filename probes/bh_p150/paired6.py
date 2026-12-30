"""Create standalone single-resident speed / answer runners pinned to the T388 audit."""
from phase6 import *

def prepare(label,receipt,quality=False):
    os.umask(0o077);audit,=work.glob('audit-*/complete.json')
    assert digest(audit)==receipt and json.loads(audit.read_bytes())['engine']==sha
    assert (audit.parent/'trace.log').read_text().splitlines()[-1].startswith('PASS ')
    assert digest(work/'bin/basalt')==sha
    dst=base/label;dst.mkdir()
    for f in ('run.py','engine_a_guard.py','requalify.py','workload.py'):shutil.copyfile(work/f,dst/f)
    s=(work/'serve.py').read_text().replace('basalt388','basalt'+label[1:]).replace('labserve388','labserve'+label[1:]).replace('T383/live',label+'/live')
    s=s.replace("unit='p150-", "cold=lab/'.scratch/T373/full'\nunit='p150-").replace("g.config.ENGINE,bank/'ids.bin'","g.config.ENGINE,cold/'ids.bin',cold/'bank.bin',bank/'ids.bin'")
    s=s.replace('zip(locks[-2:],[','zip(locks[-4:],[\'ba4f7354b8d8a636b77da2f0532b63f5d12b4dcc1d202ca58235c3d5e00cf1a2\',\'08789c67f0febc66a0a592141e47b65575b66957e6572fe40ccc0fb92b279ee2\',')
    s=s.replace('RuntimeMaxSec=40min','RuntimeMaxSec=100min' if quality else 'RuntimeMaxSec=50min')
    s=s[:s.index("if __name__=='__main__':")]
    p=(base/'T383/paired.py').read_text().replace('T383',label).replace('ADBCCBDA','ABE' if quality else 'ABEEBA').replace('i<4','i<3').replace("arm in 'BC'","arm in 'BE'").replace('str(b.bank)',"str(b.bank if arm=='E' else b.cold)")
    p=p[:p.index('        need(b.pilot.digest(Path(')]+f"        need(b.pilot.digest(Path({str(audit)!r}))=={receipt!r},'merge gate')\n"+p[p.index('        w.load();b.launch'):]
    p=p.replace('    record=dict(arm=arm',r'''    exposure=[]
    if arm!='A':
        exposure,=re.findall(r'BH exposure hot=(\d+) decode=(\d+)/(\d+) prefill=(\d+)/(\d+) cutoff=(\d+)',text)
        exposure=list(map(int,exposure));hot,d,nd,f,nf,bypass=exposure
        need(hot==int(arm=='E') and 0<d<nd and 0<f<=nf-bypass and nd%6==nf%6==0 and d+f==sum(int(x[2]) for x in peer),'exposure')
        need(text.count('BH homes L=')==hot*40,'hot placement')
    record=dict(exposure=exposure,arm=arm''')
    if quality:
        raw=(dst/'workload.py').read_text();raw=raw.replace("folder=lab/'.scratch/T378'",f"folder=lab/'.scratch/{label}'").replace('d5bd4643655c765fb76d79e32e37a2b04976875ea76ccf1da186496ba17ddaa0',digest(base/'T390/prompts.json'))
        (dst/'workload.py').write_text(raw);shutil.copyfile(base/'T390/prompts.json',dst/'prompts.json')
    for name,v in [('serve.py',s),('paired.py',p)]:
        compile(v,name,'exec');(dst/name).write_text(v)
    with (dst/'start.sha256').open('x') as fp:
        for path in sorted(list(dst.glob('*.py'))+[work/'bin/basalt',audit,here/'paired6.py']):print(digest(path),str(path.relative_to(base.parent)),file=fp)
if __name__=='__main__': prepare(sys.argv[1],sys.argv[2],len(sys.argv)>3 and sys.argv[3]=='quality')
