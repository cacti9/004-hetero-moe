import itertools
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import grade as g
import suite as s


class Test(unittest.TestCase):
    def test_integrity(self):
        q=s.questions()
        self.assertEqual(len(set(r['text'] for r in q.values())),128)
        for f in ('forward','reverse'):
            ids=s.order(f)[3:]
            self.assertEqual(len(ids),s.N)
            self.assertEqual(set(ids),{k for k,v in q.items() if v['split']=='test'})
            self.assertFalse(set(ids)&set(s.order('dev')))
        self.assertEqual(s.order('forward')[3:],s.order('reverse')[3:][::-1])

    def test_answers(self):
        for key,v in s.questions().items():
            if key[0]=='C':
                a,b=v['key']
                ans=[f'(x+{a}+y-1)//y',f'(x-{a})%y',f'{b}*((max(0,x-{a})+y-1)//y)',
                     f'max(-{a},min({b},x-y))',f'max(0,min(x+{a},y+{b})-max(x,y))',
                     f'(2*x*{a}+y)//(2*y)',f'max({a},x+(-x)%y)',
                     f'{a}+max(0,(x-{a}+y-1)//y)*y'][int(key[1])]
            else:
                ans=v['key']
            self.assertTrue(g.grade(v,' '+ans+'\n','stop'),key)
            self.assertFalse(g.grade(v,ans,'length'))
            self.assertFalse(g.grade(v,ans+' wrong','stop'))
            self.assertFalse(g.grade(v,'0' if key[0]=='C' else '','stop'))

    def test_keys(self):
        import re
        import math
        q=s.questions()
        for i,(x,y) in enumerate([(6,53),(47,29),(22,54),(20,8)]):
            row=q[f'R6{i}']
            a,b=map(int,re.findall(r'(\d+) atoms',row['text']))
            self.assertEqual(row['key'],str(a*x+b*y))
            v=q[f'R1{i}']
            self.assertEqual(int(v['key']),math.lcm(*map(int,re.findall(r'\d+',v['text'].split('?')[0]))))
            v=q[f'L3{i}']
            lines=v['text'].splitlines()
            table={cols[0]:cols[1:] for cols in (line.split(',') for line in lines[2:-1])}
            ref=table[lines[-1].split()[2].rstrip('.')][2]
            self.assertEqual(table[ref][1],v['key'])
            v=q[f'I0{i}']
            data={int(n):k for k,n in re.findall(r'([a-z]+)=(\d+)',v['text'])}
            self.assertEqual(v['key'],':'.join(data[n].upper() for n in sorted(data)[-1:-4:-1]))

    def test_malformed(self):
        v=s.questions()['C00']
        for t in ['x**y','x<<1','min(x,y,0)','max(x,y,z=2)','open(0)','x if y else x',
                  '(__import__("os"))','0x1','x\n# comment','10001','x/2', 'x'*300]:
            with self.assertRaises((g.Invalid,SyntaxError)):
                g.expression(t)
        self.assertFalse(g.grade(v,'(x+10+y-1)//y+0//(31-x)','stop'))

    def test_signs(self):
        for vals in ([1,-1,4,2,0],[-3,1,-3],[],[0]*8):
            z=[sum(t) for t in itertools.product(*[(d,-d) for d in vals])]
            self.assertEqual(g.sign_tail(vals),sum(x>=sum(vals) for x in z)/len(z))
        self.assertEqual(g.sign_tail([1]*5),.03125)

    def test_decisions(self):
        base=dict.fromkeys(s.order('forward')[3:],False)
        up={k:k[2]=='0' and int(k[1])<2 for k in base}
        runs=[{k:dict(tokens=2048,ms=32000,ttft=1) for k in s.order(m)} for m in ('forward','reverse')]
        self.assertTrue(g.stable([base,base],runs)['repeat_pass'])
        self.assertFalse(g.stable([base,up],runs)['repeat_pass'])
        self.assertFalse(g.contrast([base,base],[base,base])['quality_pass'])
        self.assertTrue(g.compare([base,base],[up,up],runs,runs)['metrics_pass'])
        self.assertFalse(g.contrast([base,base],[up,base])['quality_pass'])
        with self.assertRaises(g.Invalid):
            g.paired({},base)
        slower=[{k:dict(r,ms=36000,ttft=2) for k,r in x.items()} for x in runs]
        r=g.compare([base,base],[up,up],runs,slower)
        self.assertFalse(r['speed_pass'] or r['latency_pass'] or r['metrics_pass'])


if __name__=='__main__':
    unittest.main()
