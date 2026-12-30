"""T411 placement observation: T041 only, zero inference, fail if TT opens. No placement override."""
import os,sys,inspect
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched12 as h
from matched12 import need,svc,mx,change
os.umask(0o077);m=h.setup('audit');m.root=h.stage/'placement';m.unit='p150-geometry12.service';m.schedule=[(h.solo,'dev')];m.__file__=str(Path(__file__).resolve());m.dev=False;m.audit_gate=lambda:None
s=(h.here/'matched9.py').read_text();s=s[s.index('def one('):s.index('def inside(')]
s=change(s,'exe,pack,verify=svc.artifacts(mode)','exe,pack,verify=candidate(mode)');s=change(s,'if dev:extra.update(BH_VERIFY=\'1\',BH_DIAG=\'audit\')','extra={}')
s=s[:s.index('            ids=A.bound')]+'''            ids=A.bound(server,stock,pack)
            paths=b.check_fds(ids['engine'],cards);need(not cards and {str(p) for p in mx.PARTS}<=paths,'stock descriptors')
            text=svc.engine_log(sub);need('BH ' not in text and 'GRID id=' not in text,'TT activity')
            print('GEOMETRY',*[line for line in text.splitlines() if 'expert homes of' in line or 'expert tier' in line],sep='\\n',flush=True)
            observe()
'''+s[s.index('        finally:\n            if server.poll()'):s.index('    stats=A.check_logs')]+'''    return dict(arm=mode,ids=ids,argv=argv,exe=sha(exe),opens=opened,shape=[])
'''
exec(compile(s,'geometry12','exec'),vars(m))
if sys.argv[1:]==['audit','inside']:m.inside()
elif sys.argv[1:]==['launch']:h.candidate(h.solo);m.launch('audit')
else:raise ValueError('action')
