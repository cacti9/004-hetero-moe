import copy,json,os,sys,tempfile,unittest
from pathlib import Path
LAB=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(LAB/'scripts'))
import serial_envelope as env
import gsq_guard as gs

def rows():
    batch=[]
    for j,(i,a) in enumerate(gs.ORDER):
        start=10*j
        batch.append(dict(case=i,arm=a,exit=0,pid=1000+j,birth='1',start_ns=start,end_ns=start+6,
              logits=str(i),ledger={'blobs':100},stdout='ok',capture=str(i) if a in 'CR' else None,
              boundary=dict(cut_ns=start+3,last_watch_ns=start+2,previous=gs.CAP,phase='exit-first',watch_done_ns=start+5)))
    return batch

class Suite(unittest.TestCase):
    def test_parity(self):
        runs=rows();gs.reconcile(runs)
        for k in runs[1]:
            drift=copy.deepcopy(runs);drift[3][k]=None
            if k=='birth':continue
            if k=='pid':drift[3][k]=1001
            with self.subTest(k=k), self.assertRaises((RuntimeError,TypeError,ValueError)):gs.reconcile(drift)
    def test_scope(self):
        cases=gs.setup();self.assertEqual(len(gs.ORDER),32)
        for i,a in gs.ORDER:
            sub=gs.RUN/(str(i)+a);cmd,e,path=gs.launch(sub,cases[i],a)
            self.assertEqual(e.get('LAB348_CASE'),str(i) if a in 'CR' else None)
            self.assertEqual(path,gs.identity.STOCK if a=='S' else gs.identity.ENGINE)
            self.assertEqual(cmd[-8:-2],[str(sub/'raw'),'--expert-cache','2280','--diag-tier-frozen','--resident-budget-gib','57'])
            self.assertEqual(cmd[-1],','.join(map(str,cases[i]['ids'])))
    def test_diagnostic(self):
        d=LAB/'.scratch/T334/serial/0S';out=(d/'stdout').read_bytes();err=(d/'stderr').read_bytes()
        gs.shared.audit_logs(out,err,'S');short=b'\n'.join(out.splitlines()[:129])+b'\n'
        with self.assertRaises(RuntimeError):gs.shared.audit_logs(short,err,'S',rows=128)
        gs.shared.audit_logs(short,err.replace(b'99600 lookups',b'30720 lookups'),'S',rows=128)
    def test_pressure(self):
        env.gsq_mode();self.assertIn('--property=LimitFSIZE='+str(gs.CAP),env.command())
        with tempfile.TemporaryDirectory(dir=LAB/'.scratch') as tmp:
            env.LOG=Path(tmp)/'mock'
            for n in (31,32,33):
                env.LOG.write_text(''.join(json.dumps(dict(sample=m,swap=0,events=dict(max=0,oom=0,oom_kill=0,oom_group_kill=0),peak=1))+'\n' for m in ['pre','serial','post']*n+['final']))
                if n==32:self.assertEqual(env.pressure()['samples'],97)
                else:
                    with self.assertRaises(RuntimeError):env.pressure()

if __name__=='__main__':unittest.main()
