"""Offline mutation tests against the first sealed 23B audit. No engines or sensors."""
import json,re,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched23 as m

class TestAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.supervisor=m.setup('stq-audit');folder=cls.supervisor.root
        cls.text=m.svc.engine_log(folder/'0');cls.receipt,=json.loads((folder/'complete.json').read_bytes())['runs']
        if m.sha(folder/'complete.json')!=(folder/'accepted').read_text().strip():raise RuntimeError('unsealed')

    def parse(self,text):return self.supervisor.details(text,m.b.STQ)

    def test_real_mixed_and_empty(self):
        data=self.parse(self.text)
        self.assertEqual(data['tiles'],self.receipt['tiles'])
        self.assertTrue(any(v[3]==0 and v[4]==0 for v in data['tiles']))
        self.assertTrue(any(0<v[3]<v[2] for v in data['tiles']))
        self.assertEqual(data['exposure'][-1],0)

    def test_rejected_mutations(self):
        for old,new in [
            ('cutoff=0','cutoff=6'),('conflicts=0','conflicts=1'),
            (r'(BH TILED L=0 T=2288 tiles=2 )calls=2',r'\1calls=1'),
            (r'calls=0 hits=0 quarters=0','calls=0 hits=1 quarters=4'),
            (r'(BH TILED L=0 T=8192 .+?)quarters=\d+',r'\1quarters=0'),
            (r'BH TILED L=19 T=7999','BH TILED L=19 T=7998'),
            (r'(BH EXACT pf=1 L=20 T=2668 .+?)rows=5',r'\1rows=4'),
            (r'(BH EXACT pf=1 L=0 T=7999 )hits=\d+',r'\1hits=0'),
            ('BH parked all opened cards','no park'),('STQ22 DIRECT records=7680','unverified'),
            ('BH BYTE L=0 ','omitted '),('BH NOC fd=','omitted fd=')]:
            with self.subTest(pattern=old):
                bad,n=re.subn(old,new,self.text,count=1);self.assertEqual(n,1)
                with self.assertRaises((RuntimeError,ValueError)):self.parse(bad)

    def test_non_interchangeable_builds(self):
        with patch.dict(m.receipts,{m.b.IQ:m.receipts[m.b.STQ]}):
            with self.assertRaisesRegex(RuntimeError,'release drift'):m.artifacts(m.b.IQ,True)

    def test_unapproved_label(self):
        for key in ('iq-speed','iq-8k','stq-basepair','mx-pair'):
            with self.assertRaises((KeyError,RuntimeError)):m.which(key)

if __name__=='__main__':unittest.main()
