"""T382 merge qualification then T383 ADBCCBDA. Keep T379 fixed."""
from pathlib import Path
import sys,os,shutil,hashlib,subprocess as sp,re,json
here=Path(__file__).resolve().parent;lab=here.parents[1];old=lab/'.scratch/T379';build=lab/'.scratch/T382';out=lab/'.scratch/T383'
prev='67098178ebaa7d4563b42003ae166ab8705e03aa3c662910a4393fe187654c73'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def adapt(text,*edits):
    for a,b,n in edits:
        if text.count(a)!=n:raise ValueError((a,text.count(a)))
        text=text.replace(a,b)
    return text
def emit(p,s):
    compile(s,str(p),'exec');p.write_text(s)
def main(mode):
    os.chdir(lab);os.umask(0o077)
    assert digest(old/'start.sha256')=='78b168fe01e3d5cbbe44da726258bb433dfe4270429297910b41a9d6de2588ea'
    sp.run(['sha256sum','-c',old/'start.sha256'],check=True)
    sp.run(['sha256sum','-c','linked.sha256'],cwd=build,check=True)
    sha=digest(build/'bin/basalt');dev=mode=='audit';target=build if dev else out
    if dev:assert not list(build.glob('audit-*'))
    else:
        assert mode=='bench' and not (out/'live').exists()
        audit,=build.glob('audit-*/complete.json');data=json.loads(audit.read_bytes())
        assert data['engine']==sha and data['exact'] and digest(audit)=='f17116587040bcbdc0a22b487ceeaf7d33459bbde23923865ccbff040c7a03ac'
        assert (audit.parent/'trace.log').read_text().splitlines()[-1]=='PASS '+str([tuple(row) for row in data['peer']])
        target.mkdir(exist_ok=True)
    for f in ['run.py','engine_a_guard.py','workload.py']:shutil.copyfile(old/f,target/f)
    s=adapt((old/'serve.py').read_text(),(prev,sha,1),('.scratch/T379/live','.scratch/T383/live',1),('.scratch/T379','.scratch/T382',1),('.scratch/T377','.scratch/T382',1),('labserve379','labserve382',1),('basalt379','basalt382',1),("BH_VERIFY='1'","BH_VERIFY='1',BASALT_BH_DUP='1'",1),('    g.pack_id(); journal();', '''    need(hw.rd(hw.D[0]/'tt_serial')=='0000040331924050' and (hw.D[0]/'device').resolve().name=='0000:49:00.0','card0 identity')
    g.pack_id(); journal();''',1))
    s=s[:s.index('        for prefill in (0,1):')]+'''        for layer in (0,39):
            for pf in (0,1):
                need(any(p==pf and l==layer and 1<t<=2048 and 0<h<n for p,l,t,h,n,checked in exact),'missing boundary hits')
            need(any(p and l==layer and t>2048 and not h for p,l,t,h,n,checked in exact),'missing fallback')
        need('BH global layers=40 experts=1500' in text,'global layout')
'''+s[s.index('        result.update(peer='):]
    shutil.copyfile(here/'requalify.py',target/'requalify.py')
    s=s[:s.index('def journal():')]+'''from requalify import verify as journal
'''+s[s.index('def check():'):]
    s=adapt(s,("    need((lab/'.scratch/T374/fulldma0.log')", "    need(pilot.digest(work/'recheck/fulldma0.log')=='2d2695885f259accead91c5c8038f5bab2381d78228cbe78b9d15daeb4d549f1','post-replug gate')\n    need((lab/'.scratch/T374/fulldma0.log')",1))
    emit(target/'serve.py',s)
    if not dev:
        p=adapt((old/'paired.py').read_text(),('T379','T383',2),('ABCCBA','ADBCCBDA',2),('i<3','i<4',1),('    start=time.monotonic_ns();',"    if arm in 'BC':env.update(BASALT_BH_DUP='1')\n    start=time.monotonic_ns();",1),('        need(text.count(\'GRID id=\')', '''        need('BH global layers=40 experts=1500' in text,'layout')
        dup=re.findall(r'BH dup replacements=(\\d+) evictions=(\\d+)',text)
        need((len(dup)==1 and 0<int(dup[0][0])<=int(dup[0][1])) if arm in 'BC' else not dup,'dup toggle')
        need(text.count('GRID id=')''',1),("b.lab/'.scratch/T377/audit-1798252494027879888/complete.json'",'Path('+repr(str(audit))+')',1),('62058af8fa8691937f41d2e94bd8c4f29076b16bf744ede53b858bd773d55254',digest(audit),1))
        emit(target/'paired.py',p)
        emit(target/'summarize.py',adapt((old/'summarize.py').read_text(),('T379','T383',2),('six exits','eight exits',1),('ABCCBA','ADBCCBDA',1),('i<3','i<4',1),('(0,5)','(0,7)',1),(prev,sha,1),("'ABC'","'ABCD'",1),('review4.json','review5.json',1)))
    files=[here/f for f in ['phase5.py','global.py','global_load.inc','duplicate.patch']]+sorted(target.glob('*.py'))+[lab/'.scratch/T378/prompts.json',build/'bin/basalt',build/'global_peer.cpp',build/'global_peer.o']
    (target/'start.sha256').write_bytes(sp.check_output(['sha256sum',*(p.relative_to(lab) for p in files)]))
if __name__=='__main__':main(sys.argv[1])
