"""T412: authenticated daily launcher, stock isolation and dual clean park."""
import sys,inspect,types,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import smoke9 as s, p150_native as mx,p150_service as svc
from dual9 import change
from install_p150 import sha,need,DEST

def main():
    os.umask(0o077);out=s.lab/'.scratch/T412/smoke';out.mkdir(mode=0o700)
    need(sha(Path(s.__file__))=='96c5ef45ec9863e79ec642842cfc320b4bbb8b31df0cbfc4b4df9f64c2895819','smoke source')
    need((DEST/'native-active.json').read_bytes()==mx.commit(),'not installed')
    code=change(inspect.getsource(s.smoke),'expected=binding.resolve(serials)','expected=binding.resolve(serials) if serials else ()')
    code=change(code,"(session/'parked').exists()", "(session/('parked' if serials else 'stopped')).exists()")
    code=change(code,"text.count('BH parked all opened cards')==1", "text.count('BH parked all opened cards')==int(bool(serials))")
    code=change(code,'parked=True','parked=bool(serials)')
    g=types.SimpleNamespace(**vars(s));exec(compile(code,'smoke12','exec'),vars(g))
    for mode,serials in [(mx.SOLO,()),(mx.DUAL,(s.binding.A,s.binding.B))]:
        svc.health(mode,pre=True);g.smoke(mode,serials,out);svc.health(mode)
        r=s.json.loads((out/(mode+'.json')).read_bytes());text=svc.engine_log(Path(r['session']))
        need(mx.geometry(text,mode)==mx.SHAPE and sha(DEST/mode/'bin/basalt')==mx.PINS[mode],'native placement')
        need(all(x not in text for x in ('BH BYTE','BH NOC','BH EXACT','BH occupancy','BH DIFFER')),'diagnostics')
        need(svc.command('systemctl','--user','is-active','qwen-asr.service')=='active','ASR')
    print('PASS native smoke')
if __name__=='__main__':main()
