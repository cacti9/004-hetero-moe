"""T416, only after authorized deployment: alias-aware launch, inference, FD and SIGTERM checks."""
import inspect,sys,types,os,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched13 as h, smoke9 as s
from release13 import PINS,service
from matched13 import sha,need,stage,change,svc,DEST,mx

def prepare():
    need(sha(Path(s.__file__))=='96c5ef45ec9863e79ec642842cfc320b4bbb8b31df0cbfc4b4df9f64c2895819','smoke drift')
    src=change(inspect.getsource(s.smoke),'def smoke(mode,serials,out):','def smoke(mode,serials,out,ctx):')
    src=change(src,"'--mode',mode,'--port',str(port)","'--mode',mode,'--port',str(port),'--max-context',str(ctx)")
    src=change(src,"model='basalt'","model=svc.model_alias(mode)")
    src=change(src,'        ready=time.monotonic()-start',"        need(('model='+svc.model_alias(mode)+' ').encode() in buf,'alias')\n        ready=time.monotonic()-start")
    src=change(src,"out/(mode+'.json')","out/(mode+'-'+str(ctx)+'.json')")
    src=change(src,'result=dict(mode=mode,','result=dict(mode=mode,context=ctx,alias=svc.model_alias(mode),')
    g=types.SimpleNamespace(**vars(s));g.svc=svc;exec(compile(src,'smoke13','exec'),vars(g));return g.smoke

def main():
    smoke=prepare();profiles=[(mx.DUAL,8192),(mx.DUAL,262144),('speed2',262144)]
    if sys.argv[1:]==['--check']:
        print('Offline smoke plans only',[(svc.model_alias(m),ctx) for m,ctx in profiles]);return
    need(sys.argv[1:]==['run'],'run|--check');h.authorize('smoke')
    need(sha(service)==sha(stage/'p150_service.py') and svc.CAP_PINS==PINS,'operator launcher')
    out=stage/'smoke';out.mkdir(mode=0o700)
    for mode,ctx in profiles:
        h.authorize('smoke');svc.health(mode,pre=True)
        exe,_,guard=svc.artifacts(mode,ctx);need(sha(exe)==PINS[mode],'candidate drift')
        smoke(mode,(s.binding.A,s.binding.B),out,ctx);guard();svc.health(mode,pre=True)
        r=json.loads((out/(mode+'-'+str(ctx)+'.json')).read_bytes());text=svc.engine_log(Path(r['session']))
        need(f'context {ctx} tokens ' in text and not any(x in text for x in ('BH EXACT','BH BYTE','BH TILED','BH DIFFER')),'context or diagnostics')
    h.authorize('smoke');print('PASS T416 smoke')
if __name__=='__main__':os.umask(0o077);main()
