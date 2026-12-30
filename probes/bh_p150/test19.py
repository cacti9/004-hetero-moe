"""Offline only: no engine, HTTP, CUDA, card or service access."""
import subprocess as sp,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
import diagnose19 as d
from test18 import fixture
from build19 import bh

class Tests(unittest.TestCase):
    def test_mock_observer(self):
        with tempfile.TemporaryDirectory(dir=d.stage) as tmp:
            test=Path(tmp)/'test'
            sp.run(['g++','-std=c++20','-O2','-Wall','-Wextra','-Werror',f'-I{bh}/src',f'-DDIR19="{tmp}"',here/'test19.cpp','-o',test],check=True)
            log=sp.run([test],capture_output=True,text=True,check=True).stderr
            for term in ['nonfinite=8 inactive_nonzero=0','(0,47,0xff80)','(0,5119,0x7fc1)','capture=1 entries=8','input_eq=1 gather_eq=1 H_bad=0 pack_bad=0 H_pack_diff=0','tile=119 lane=31','weights=[ 0x1p-2 0x1p-3 ]']:
                self.assertIn(term,log)
            self.assertEqual(log.count('BH19 i='),8)
        sp.run([d.stage/'cpu/replay','--cpu-test'],check=True)

    def test_disarmed(self):
        with patch.object(d,'APPROVAL',None), patch.object(d.h,'inactive',side_effect=AssertionError('service access')):
            for label in ['hi','long','speed']:
                with self.assertRaisesRegex(RuntimeError,'permission required'):d.authorize(label)

    def test_retired_supervisor(self):
        # T440 is pinned to a historical launcher; never admit the current one.
        with self.assertRaisesRegex(RuntimeError,'scope/launcher'):d.setup('hi')

    def test_requests(self):
        from unittest.mock import Mock
        import request19
        # Isolate only the request builder from the retired T389/T436 runner.
        for label,n,roles in [('hi',5,['user']),('long',34122,['system','user'])]:
            runner=Mock(w=request19)
            with patch.object(d,'SERVICE',d.sha(Path(d.svc.__file__))), patch.object(d.h,'setup',return_value=runner):
                m=d.setup(label)
            self.assertEqual(m.schedule,[(d.c.DUAL,label)])
            self.assertEqual(m.root,d.stage/label);self.assertEqual(m.ref,'T440')
            r=m.plan['rows'][label];self.assertEqual(r['prompt_n'],n)
            p=m.A.client.payload(r);self.assertEqual([v['role'] for v in p['messages']],roles)
            self.assertEqual(m.w.sha(m.w.blob(p)),r['request_sha'])

    def test_acceptance(self):
        for label in d.LABELS:
            text=fixture(16,34,140)[1]
            for c in (0,1):
                text+=f'BH19 layer={c} card={c} seq=1 T=1 pf=0 max_x=3 max_bf=3 nonfinite=0 inactive_nonzero=0 bad8=\n'
                text+=f'BH card={c} prefill=0 calls=20 pairs=30\nBH card={c} prefill=1 calls=0 pairs=0\nBH logical slot={c} decode=30 prefill=0\n'
            nf=0
            if label=='long':
                for t,k in [(4398,1730)]+[(8192,8192)]*3+[(5147,2479)]:
                    text+=f'prefill chunk of {t} tokens, {k} of them to layer 20:\n';nf+=120*(2*t-k)
            text+=f'BH exposure hot=1 decode=60/240 prefill=0/{nf} cutoff={nf}\nBH parked all opened cards\n'
            self.assertEqual(d.details(text,d.c.DUAL,label)['shape'],[16,34,140])
            for before,after in [('seq=1','seq=2'),('pf=0','pf=1'),('nonfinite=0','nonfinite=1'),('decode=30','decode=29'),('BH parked','BH missing'),('calls=0','calls=1'),('layer=1 card=1','layer=1 card=0')]+([('1730','1731')] if nf else []):
                with self.assertRaises(RuntimeError):d.details(text.replace(before,after,1),d.c.DUAL,label)

if __name__=='__main__':unittest.main()
