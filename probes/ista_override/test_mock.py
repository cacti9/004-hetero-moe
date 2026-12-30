from dataclasses import replace
from math import sqrt
from functools import reduce
from operator import add
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from mock import ARMS,D,K,PATHS,SELECTED,Session,decode,evaluate,mse,source


def fixture(n):
    rng = Random(150)
    data = []
    for t in range(n):
        ids = (0,2,4,8,9,11) if t%4!=3 else (5,6,7,8,9,10)
        top = tuple((ids[(k+t)%K], (k+1)/16) for k in range(K))
        data.append((tuple(rng.uniform(-2,2) for _ in range(D)),top,
                     tuple(rng.uniform(-1,1) for _ in range(D))))
    return data


def places(shift):
    return {e:PATHS[(shift+e)%len(PATHS)] for e in range(12)}


def oracle(layer, rows, arm, draft=False):
    # Direct router loop, no grouping, shadow stock results, cache or tickets.
    out = []
    for x,top,shared in rows:
        weighted = []
        for e,w in top:
            ref = not draft and arm!='stock' and (layer,e) in SELECTED
            kind = 'D' if draft else arm if ref else 'I'
            weighted.append([w*v for v in evaluate(source(layer,e,kind),x,ref)])
        # Python's compensated sum is not a router-order left fold.
        out.append(tuple(reduce(add,col,0.)+bias for col,bias in zip(zip(*weighted),shared)))
    return tuple(out)


class Override(unittest.TestCase):
    def test_all_phases_cache_and_draft(self):
        rows = fixture(17)
        for arm in ARMS:
            session = Session(arm)
            for layer in (0,1):
                expected = oracle(layer,rows,arm)
                draft = oracle(layer,rows[:3],arm,True)
                for i,path in enumerate(PATHS):
                    paths = places(i)
                    if i%2:
                        session.cache.clear()
                    self.assertEqual(session.run('prompt-chunk',layer,rows,paths),expected)
                    self.assertEqual(session.run('prompt-step',layer,rows[:8],paths),expected[:8])
                    self.assertEqual(session.run('target',layer,rows[:1],paths),expected[:1])
                    # Even rejected suffixes must have used the target, never DSpark.
                    self.assertEqual(session.run('verify',layer,rows[:i+1],paths),expected[:i+1])
                    count = len(session.history)
                    self.assertEqual(session.run('draft',layer,rows[:3],paths),draft)
                    self.assertEqual(len(session.history),count)
            for key,digest in session.pins.items():
                witnesses = [(phase,p,h) for phase,k,r,p,h in session.history if k==key]
                self.assertEqual(set(p for _,p,_ in witnesses),set(PATHS))
                self.assertEqual(set(ph for ph,_,_ in witnesses),{'prompt-step','prompt-chunk','target','verify'})
                self.assertEqual({h for _,_,h in witnesses},{digest})

    def test_verification_prefix_and_exposure(self):
        rows = fixture(8)
        for arm in ARMS[1:]:
            s = Session(arm)
            expected = oracle(0,rows,arm)
            for n in range(1,9):
                start = len(s.history)
                self.assertEqual(s.run('verify',0,rows[:n],places(n)),expected[:n])
                visits = s.history[start:]
                self.assertEqual(len(visits),2*(n-n//4))
                self.assertEqual(len({r for _,_,r,_,_ in visits}),len(visits))
                # Acceptance cut after row zero; replay next token, no identity drift.
                self.assertEqual(s.run('target',0,rows[1:2],places(n+1)),expected[1:2])

    def test_bad_payload_and_stale(self):
        b = source(0,0,'F')
        g,u,d = b.projections
        for bad in [None,source(0,4,'F'),source(1,0,'F'),source(0,0,'I'),source(0,0,'MSE'),
                    replace(b,projections=(u,g,d)),replace(b,projections=(g,u)),
                    replace(b,projections=(g,u,source(0,0,'I').projections[2]))]:
            s = Session('F')
            s.cache[0,0] = bad
            with self.assertRaises(ValueError):
                s.run('target',0,fixture(1),places(0))
            self.assertFalse(s.history)
            with self.assertRaises(ValueError):
                s.run('target',0,fixture(1),places(5))
        for bad in [lambda x:None,lambda x:replace(x,digest='stock'),
                    lambda x:replace(x,output=(float('nan'),)*D),
                    lambda x:replace(x,ticket=x.ticket[:-1]+(-1,)),
                    lambda x:replace(x,ticket=('other',)+x.ticket[1:]),
                    lambda x:replace(x,ticket=(x.ticket[0],0)+x.ticket[2:])]:
            s = Session('MSE')
            with self.assertRaises(ValueError):
                s.run('verify',0,fixture(3),places(5),fault=bad)
            self.assertFalse(s.history)

    def test_cache_independent_manifest(self):
        for path in ('fallback','refill','mapped'):
            s = Session('F')
            s.run('prompt-step',0,fixture(1),places(0))
            store = s.recovery if path=='fallback' else s.sidecar
            # Wrong bytes falsely labelled as the correct layer/expert/variant.
            store[0,0] = replace(source(0,0,'I'),key=(0,0,'F'))
            with self.assertRaises(ValueError):
                s.run('verify',0,fixture(1),{**places(0),0:path})
        s = Session('MSE')
        s.recovery.clear()
        with self.assertRaises(ValueError):
            s.run('target',0,fixture(1),places(5))
        s = Session('F')
        s.arm = 'I'
        with self.assertRaises(ValueError):
            s.run('target',0,fixture(1),places(0))

    def test_negative_routes(self):
        x,top,add = fixture(1)[0]
        for bad in (top[:-1],top[:-1]+top[:1],top[:-1]+((-1,.5),),top[:-1]+((384,.1),)):
            with self.assertRaises(ValueError):
                Session('I').run('target',0,[(x,bad,add)],places(0))

    def test_encoding(self):
        self.assertEqual([decode(i,127) for i in range(8)],[0.,.5,1.,1.5,2.,3.,4.,6.])
        self.assertEqual(decode(15,126),-3.)
        with self.assertRaises(ValueError): decode(1,255)
        self.assertEqual(mse((0.,)*16),(0.,)*16)
        # Magnitude tie at a half-step uses nearest even, not truncation.
        self.assertEqual(mse((7.,)*14+(1.5,2.5)),(7.,)*14+(2.,2.))

    def test_controls(self):
        rows = fixture(8)
        out = {a:Session(a).run('verify',0,rows,places(5)) for a in ARMS}
        self.assertEqual(len({Session(a).identity for a in ARMS}),4)
        for t in (3,7):
            self.assertEqual(len({v[t] for v in out.values()}),1)
        def norm(x): return sqrt(sum(v*v for row in x for v in row))
        for a,b in [('I','stock'),('F','I'),('MSE','I'),('MSE','F'),('F','stock'),('MSE','stock')]:
            delta = [[v-w for v,w in zip(x,y)] for x,y in zip(out[a],out[b])]
            self.assertGreater(norm(delta),0)
            print(f'{a} vs {b}: {100*norm(delta)/norm(out[b]):.6f}%')


if __name__=='__main__':
    unittest.main(verbosity=2)
