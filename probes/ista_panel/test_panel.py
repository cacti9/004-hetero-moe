"""Synthetic full-width checks. Never open a pack, saved plan, receipt or model output."""
import copy
import json
import math
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import panel as p


class Encoder:
    bos_token,USER_SP_TOKEN,ASSISTANT_SP_TOKEN,thinking_end_token,eos_token='αβγδε'
    def encode_messages(self,messages,thinking_mode,drop_thinking):
        if thinking_mode!='chat' or not drop_thinking or [m['role'] for m in messages]!=['user','assistant']:
            raise ValueError('chat')
        q,a=(m['content'] for m in messages)
        return 'αβ'+q+'γδ'+a+'ε'


class Toy:
    ids=dict(zip('αβγδε',(0,2,3,4,1)))
    ids.update({chr(i):i for i in range(32,127)})
    ids[',1']=128
    tokens={i:s for s,i in ids.items()}
    token_types=[3]*5+[1]*124
    def encode(self,text,parse_special):
        if not parse_special:
            raise ValueError('control parsing')
        return [self.ids[s] for s in re.findall(',1|.',text)]
    def decode(self,ids,errors):
        return ''.join(self.tokens[i] for i in ids)
    def token_bytes(self,i):
        return self.tokens[i].encode()
    def _split(self,text):
        # Independent ASCII projection, numeric spans precede word/punctuation splitting.
        parts=[]
        for token in re.split(r'([0-9]{1,3})',text):
            parts.extend(re.findall(r'[0-9]+|[^ A-Za-z0-9][A-Za-z]+| ?[A-Za-z]+| ?[^ A-Za-z0-9]+| +',token))
        return parts


def fake():
    prev=p._helper('probes/ista_loss_plan/plan.py',p.T208)
    toy=Toy()
    return toy,Encoder(),prev.ascii_split,lambda pieces:toy.encode(''.join(pieces),True),'a'*64


def predict(c,fail=None):
    x=np.zeros((len(c['ids']),p.VOCAB),dtype=np.float32)
    x[:,0]=np.nan
    for i in c['answer_indices']+c['eos_indices']:
        x[i-1,0]=0
        x[i-1,c['ids'][i]]=0 if i==fail else 16
    return x


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(p,'_codec',side_effect=fake):
            cls.cases=p.build()
        cls.raw=p.blob(cls.cases)
        cls.pin=p.digest(cls.raw)
        cls.a=[p.score(c,predict(c)) for c in cls.cases]

    def test_manifest(self):
        self.assertEqual(p.load(self.raw,self.pin),self.cases)
        self.assertEqual([c['case'] for c in self.cases],list(range(1,9)))
        self.assertEqual([i for i,_ in p.SCHEDULE[::2]],list(p.ORDER))
        self.assertEqual(''.join(a for _,a in p.SCHEDULE[::2]),'ABBABAAB')
        self.assertEqual(len(p.SCHEDULE),16)
        self.assertEqual(len(set(p.SCHEDULE)),16)
        c=self.cases[0]
        self.assertIn(c['ids'].index(128),c['alnum_indices'])
        self.assertTrue(all(len(c['ids'])<=512 for c in self.cases))
        self.assertTrue(all(r['exact'] for r in self.a))

    def test_reject_manifest(self):
        with self.assertRaises(ValueError): p.load(self.raw,'0'*64)
        with self.assertRaises(ValueError): p.load(self.raw+b' ',p.digest(self.raw+b' '))
        for field,value in [('answer_indices',[1]), ('eos_indices',[]), ('controls',[0,2,3,3,1]),
                            ('alnum_indices',[]), ('case',True), ('item_sha256','a'*64)]:
            panel=copy.deepcopy(self.cases)
            panel[0][field]=value
            with self.assertRaises(ValueError): p.verify(panel,p.digest(p.blob(panel)))
        with patch.object(p,'_codec',return_value=(*fake()[:3],lambda _:[], 'a'*64)):
            with self.assertRaisesRegex(ValueError,'BPE'): p.build()

    def test_alignment_ties_masks(self):
        c=self.cases[1]
        fail=next(i for i in c['answer_indices'] if i not in c['alnum_indices'])
        x=predict(c,fail)
        x.flags.writeable=False
        result=p.score(c,x)
        good=math.log1p((p.VOCAB-1)*math.exp(-16))
        n=len(c['answer_indices'])
        self.assertAlmostEqual(result['mean_answer_nll'],(good*(n-1)+math.log(p.VOCAB))/n,places=12)
        self.assertAlmostEqual(result['mean_alnum_nll'],good,places=12)
        self.assertAlmostEqual(result['eos_nll'],good,places=12)
        self.assertEqual(result['first_mismatch'],c['answer_indices'].index(fail))
        self.assertFalse(result['exact'])
        end=p.score(c,predict(c,c['eos_indices'][0]))
        self.assertEqual(end['first_mismatch'],'eos')
        self.assertAlmostEqual(end['mean_answer_nll'],good,places=12)
        self.assertAlmostEqual(end['eos_nll'],math.log(p.VOCAB),places=12)

    def test_logit_contract(self):
        c=self.cases[0]
        x=predict(c)
        for bad in (x[:-1],x.T,x[:,:-1],np.broadcast_to(1.,x.shape)):
            with self.assertRaises(ValueError): p.score(c,bad)
        for i in c['answer_indices'][:1]+c['eos_indices']:
            for v in (math.nan,math.inf,-math.inf):
                x[i-1,0]=v
                with self.assertRaises(ValueError): p.score(c,x)
                x[i-1,0]=0
        uniform=np.broadcast_to(np.float32(1e30),x.shape)
        self.assertAlmostEqual(p.score(c,uniform)['mean_answer_nll'],math.log(p.VOCAB))

    def test_summary(self):
        a=copy.deepcopy(self.a)
        b=copy.deepcopy(self.a)
        for dst,j in ((a,0),(b,1),(a,2),(b,2)):
            c=self.cases[j]
            dst[j]=p.score(c,predict(c,c['answer_indices'][0]))
        report=p.paired(self.cases,a,b,self.pin)
        self.assertEqual(report['exact'],dict(a=6,b=6,a_only=1,b_only=1,both=5,neither=1))
        m=report['metrics']['mean_answer_nll']
        self.assertLess(m['deltas'][0],0)
        self.assertGreater(m['deltas'][1],0)
        self.assertAlmostEqual(m['mean_delta'],(m['deltas'][0]+m['deltas'][1])/8)
        self.assertAlmostEqual(m['stock_order_means']['A'],m['deltas'][1]/4)
        self.assertNotIn('"ids"',json.dumps(report,allow_nan=False))
        for bad in (b[:-1],b[::-1],b+[b[0]],[dict(b[0],case_sha256='x')]+b[1:],
                    [dict(b[0],mean_answer_nll=math.nan)]+b[1:],[dict(b[0],first_mismatch=True)]+b[1:]):
            with self.assertRaises(ValueError): p.paired(self.cases,a,bad,self.pin)


if __name__=='__main__':
    unittest.main()
