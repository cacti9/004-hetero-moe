"""Authorized T418 smoke, both contexts. Offline preparation: --check."""
import os,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from release14 import a,private,target,h,stage,need,svc,service,sha,dual,CANDIDATE
import smoke13 as old

def main():
    need(sha(a.here/'smoke13.py')=='eecb71a53568f7a3fa31ae02b6b09f9fe8499f6ee6654e6365db874ccdfc6ade','smoke drift')
    smoke=old.prepare()
    if sys.argv[1:]==['--check']:
        print('Offline T418 smoke plans only',svc.model_alias(dual),8192,262144);return
    need(sys.argv[1:]==['run'],'run|--check');h.authorize('smoke')
    need(sha(service)==sha(private) and svc.bank_path(dual)==target and svc.CAP_PINS[dual]==CANDIDATE,'launcher')
    out=stage/'smoke';out.mkdir(mode=0o700)
    for ctx in [8192,262144]:
        h.authorize('smoke');svc.health(dual,pre=True);exe,_,guard=svc.artifacts(dual,ctx);need(sha(exe)==CANDIDATE,'ELF')
        smoke(dual,(svc.binding.A,svc.binding.B),out,ctx);guard();svc.health(dual,pre=True)
        r=json.loads((out/f'{dual}-{ctx}.json').read_bytes());text=svc.engine_log(Path(r['session']))
        need(f'context {ctx} tokens ' in text and not any(x in text for x in ('BH EXACT','BH BYTE','BH TILED','BH DIFFER')),'context or diagnostics')
        print('aligned shape',ctx,h.geometry(text,dual))
    h.authorize('smoke');print('PASS T418 smoke')
if __name__=='__main__':os.umask(0o077);main()
