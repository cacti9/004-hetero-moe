"""Synthetic predictors only. No inference, artifacts besides frozen plan, or CLI subprocesses."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan as p


class Diagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = (p.OUT/'plan.json').read_bytes()
        if p.digest(raw) != p.FROZEN:
            raise ValueError('file drift')
        cls.plan = json.loads(raw)
        cls.shape = (len(cls.plan['ids']), p.VOCAB)

    def test_regenerate_and_boundaries(self):
        a = self.plan
        self.assertEqual(p.build(),a)
        self.assertEqual((len(a['ids']),len(a['turns']),len(a['answer_indices'])), (415,18,29))
        self.assertEqual(a['eos_indices'],[i for i,tok in enumerate(a['ids']) if tok==1])
        for turn in a['turns']:
            slots = turn['answer_indices']
            self.assertEqual(slots,list(range(slots[0],turn['eos_index'])))
        self.assertEqual(len(set(a['answer_indices']) & set(a['eos_indices'])),0)

    def test_uniform(self):
        for base in (0,1e30,-1e30):
            scores=p.score(self.plan,np.broadcast_to(np.float32(base),self.shape))
            self.assertAlmostEqual(scores['mean_answer_nll'],math.log(p.VOCAB),places=12)
            self.assertAlmostEqual(scores['mean_turn_nll'],math.log(p.VOCAB),places=12)
            self.assertEqual(set(scores),{'mean_answer_nll','mean_turn_nll','answer_tokens','unit','per_turn','plan_sha256'})
            self.assertEqual(len(scores['per_turn']),18)
            json.dumps(scores,allow_nan=False)

    def test_alignment_weights_and_eos_exclusion(self):
        # Only scored predictor rows are finite. The rest, including rows
        # predicting EOS and the unused final row, MUST be ignored.
        a=self.plan
        x=np.zeros(self.shape,dtype=np.float32)
        x[:,0]=np.nan
        turns=[]
        all_losses=[]
        for t in a['turns']:
            expected=[]
            for i in t['answer_indices']:
                x[i-1,0]=0
                boost=len(t['answer_indices'])*3
                x[i-1,a['ids'][i]]=boost
                expected.append(math.log1p((p.VOCAB-1)*math.exp(-boost)))
            all_losses.extend(expected)
            turns.append(math.fsum(expected)/len(expected))
        x.flags.writeable=False
        result=p.score(a,x)
        np.testing.assert_allclose([t['mean_answer_nll'] for t in result['per_turn']],turns,atol=1e-12)
        self.assertAlmostEqual(result['mean_answer_nll'],math.fsum(all_losses)/29,places=12)
        self.assertAlmostEqual(result['mean_turn_nll'],math.fsum(turns)/18,places=12)
        self.assertNotAlmostEqual(result['mean_turn_nll'],result['mean_answer_nll'])

    def test_extreme_values(self):
        x=np.zeros(self.shape,dtype=np.float32)
        for i in self.plan['answer_indices']:
            x[i-1,self.plan['ids'][i]]=10000
        self.assertEqual(p.score(self.plan,x)['mean_answer_nll'],0.)
        for i in self.plan['answer_indices']:
            x[i-1,self.plan['ids'][i]]=-10000
        self.assertAlmostEqual(p.score(self.plan,x)['mean_answer_nll'],10000+math.log(p.VOCAB-1))

    def test_reject(self):
        x=np.zeros(self.shape,dtype=np.float32)
        for wrong in (x[:-1],x[:,1:],x.T,np.broadcast_to(0.,self.shape)):
            with self.assertRaises(ValueError):
                p.score(self.plan,wrong)
        for key in ('answer_indices','eos_indices','ids','turns'):
            changed=copy.deepcopy(self.plan)
            changed[key].pop()
            with self.assertRaises(ValueError):
                p.score(changed,x)
        for bad in (np.nan,np.inf,-np.inf):
            x[self.plan['answer_indices'][0]-1,0]=bad
            with self.assertRaises(ValueError):
                p.score(self.plan,x)


if __name__=='__main__':
    unittest.main()
