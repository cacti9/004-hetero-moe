"""T407: daily launcher, one resident at a time. Run only the six upgraded peers."""
import json,os,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from smoke9 import smoke,binding,lab,need,sha
from install_p150 import DEST,FAST_COMMIT,FAST_PINS,DUAL
import p150_service as svc

out=lab/'.scratch/T407'
modes=('speed2','ram2','iq2-dual','speed','ram','iq2')

def validate(mode,serials):
    r=json.loads((out/(mode+'.json')).read_bytes())
    folder=Path(r['session']);log,=folder.glob('.cache/basalt/*/engine.log')
    need(r['mode']==mode and sha(log)==r['log_sha'] and r['parked'] and r['exit']==0 and r['status']==200,'smoke')
    need(sorted(serials)==sorted(r['opens']) and (folder/'parked').exists() and not (folder/'api-key').exists(),'opens or park')
    text=log.read_text()
    need('BH EXACT' not in text and 'BH150R' not in text and 'BH BYTE' not in text and 'BH NOC' not in text,'debug mode')
    need(re.findall(r'TIER final: .*?dropped (\d+),',text)==['0'],'drops')
    bank,=re.findall(r'BH loaded width=75 bytes=\d+ seconds=([\d.]+)',text)
    need(sha(DEST/mode/'bin/basalt')==FAST_PINS[mode],'ELF')
    print(mode,'Ready %.3f bank %s exit %.3f'%(r['ready_s'],bank,r['total_s']),flush=True)

if __name__=='__main__':
    os.umask(0o077)
    need(sys.argv[1:] in (['run'],['report']) and (DEST/'fast-pins.json').read_bytes()==FAST_COMMIT,'usage: smoke10b.py run|report')
    for mode in modes:
        serials=(binding.A,binding.B) if mode in DUAL else (binding.A,)
        if sys.argv[1]=='run':
            need(not (out/(mode+'.json')).exists(),'already tested '+mode)
            smoke(mode,serials,out)
            svc.health(mode)
        validate(mode,serials)
