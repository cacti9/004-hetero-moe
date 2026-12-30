"""Offline cohort tests and preflight using only T207 archived metadata/T206 digest table."""
from pathlib import Path
from copy import deepcopy
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import fp4_serial_pair as f


def fake():
    runs={}
    for i,(name,loss) in enumerate(zip(f.ORDER,[1.,2.,4.,3.],strict=True)):
        runs[name]=dict(pid=2+i,birth=i,start_ns=2*i,end_ns=2*i+1,tier={},exit=0,lookups=99600,
                        logits=str(name[0]),score=dict(answer_tokens=29,plan_sha256=f.cli.plan.FROZEN,
                        mean_answer_nll=loss,mean_turn_nll=loss,
                        per_turn=[dict(turn=j+1,family='test',answer_tokens=1+(j<11),mean_answer_nll=loss) for j in range(18)]))
    return runs


class TestPair(unittest.TestCase):
    def test_order(self):
        runs=fake(); result=f.compare(runs)
        self.assertEqual(result['mean_answer_nll'],dict(abba=[1.,2.,4.,3.],pairs=[1.,1.],delta=1.,stock_repeat=2.,hybrid_repeat=2.))
        self.assertEqual(len(result['per_turn']),18)
        runs['a2']['logits']='other'
        self.assertFalse(f.compare(runs)['same_stock'])
        self.assertTrue(f.compare(runs)['same_hybrid'])

    def test_rejections(self):
        for key,v in [('exit',9),('lookups',99601),('birth',0),('start_ns',0),('score',None)]:
            runs=fake()
            if key=='score': runs['a1']['score']['per_turn'][2]['family']='bad'
            else: runs['b1'][key]=v
            if key=='birth':runs['b1']['pid']=runs['a1']['pid']
            with self.assertRaises(RuntimeError): f.compare(runs)
        for key,v in [('answer_tokens',28),('plan_sha256','bad'),('mean_answer_nll',float('nan')),('mean_turn_nll',-1),('per_turn',[])]:
            runs=fake();runs['b1']['score'][key]=v
            with self.assertRaises(RuntimeError): f.compare(runs)
        with self.assertRaises(RuntimeError): f.compare(dict(reversed(list(fake().items()))))

    def test_layout(self):
        _,table,body,meta=f.shape()
        self.assertEqual(table['experts'][:2],(459276288,119439360000))
        self.assertEqual(body.splitlines()[1],b'0 39 39 0 18800640')
        self.assertEqual(len(meta),4571499)

    def test_args(self):
        x=dict(ids=[0,3,4,1])
        a,b=[f.cli.arguments(x,model,Path('out')) for model in ('stock','candidate')]
        self.assertEqual([j for j,(u,v) in enumerate(zip(a,b,strict=True)) if u!=v],[2])
        for flag,value in [('--spec','0'),('--suffix-draft','0'),('--max-new','1'),('--tokens','0,3,4,1'),('--gpu','0')]:
            self.assertEqual(a[a.index(flag)+1],value)
        self.assertIn('--diag-serial-prompt',a)


if __name__=='__main__': unittest.main()
