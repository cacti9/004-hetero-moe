"""Host-only T447 routing check with disk guards."""
import os, sys, subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import stripe22 as d
from stripe22 import T,sha,need
if __name__=='__main__':
    os.umask(0o077);verify=d.sealed();d.svc.journal();log=T/'check.log'
    with log.open('x') as out:
        p=sp.Popen([T/'check',d.layout],env={'BASALT_STQ_STRIPE':str(d.data)},stdout=out,stderr=sp.STDOUT)
        try:
            while True:
                verify()
                try:p.wait(timeout=1);break
                except sp.TimeoutExpired:continue
        finally:
            if p.poll() is None:p.terminate();p.wait()
    verify();d.svc.journal();need(p.returncode==0 and 'PASS STQ22' in log.read_text(),'CPU parity')
    d.write(dict(log=sha(log),test=sha(T/'check'),build=sha(T/'build.json'),peak_mC=d.peak,low=d.low),T/'check.json');print('PASS',sha(T/'check.json'))
