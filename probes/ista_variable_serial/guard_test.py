"""Offline T326 diagnostics. No CLI launch, GPU, model, or payloads."""
from copy import deepcopy
from pathlib import Path
import sys
import json
import unittest
lab=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(lab/'scripts'),str(lab/'probes/ista_variable_receipt')]
import ista_cache_guard as c
from test_receipt import mock


def fixtures():
    runs=[]
    for i,arm in enumerate(c.ORDER):
        mode,victim=c.ARMS.get(arm,('uniform','stock'))
        banner,err=mock(mode,victim)
        err=err.replace(b'vmm=1',b'vmm=0')
        err=b'basalt generate: RAM floor 19.6 GiB of 78.5 GiB free\n'+err
        err=err.replace(b'LAB313 mode=',b'basalt generate: sampling greedy\nbasalt generate: prompt 14752 ms, 1 tokens in 0 ms\nLAB313 mode=')
        if arm not in c.ARMS:
            s=err.splitlines()
            s=s[:1]+[b'basalt deepseek41: expert homes of 384 per layer: main card 33, second card 0, RAM 204, file 147; main card copies 0 (23500 MiB free as the tier opened)',
                'basalt: warning: 5880 experts on SSD (41.0 GiB) · free 41.0 GiB RAM, or --gpu 0,1 --gpu-mode peer'.encode(),s[1],
                b'basalt deepseek41: RAM expert tier 56.8 GiB (204 of 384 experts per layer) loaded in 22.5 s',s[2],
                b'basalt deepseek41: VRAM expert tier seed: 960 of 960 copy slots filled from the 204 experts a layer held in RAM']+s[43:45]+s[-3:-1]
            err=b'\n'.join(s)+b'\n'
        out=banner+b''.join(f'R {i} 0\n'.encode() for i in range(414))+b'T 0\n'
        ledger=c.audit_logs(out,err,arm)
        prior=json.loads(c.HISTORY.read_bytes())
        if arm in 'SOAB':ledger=prior['table'][arm]
        else: ledger['route']=prior['table']['A']['route']
        offset=i*1000
        memory=[[offset+j*10+1,offset+j*10+4,row*c.pss.STRIDE,(row+1)*c.pss.STRIDE,64*2**30] for j,row in enumerate([99,155,250,301])]
        yield dict(exit=0,start_ns=offset,end_ns=offset+100,pid=i+1,birth='1',logits=prior['logits'],score={},arm=arm,ledger=ledger,memory=memory,bin_pss=[64*2**30]*2,
                   boundary=dict(previous=c.CAP,last_watch_ns=offset+80,cut_ns=offset+90,watch_done_ns=offset+95,phase='unreaped'))


class Guard(unittest.TestCase):
    def test_plan(self):
        runs=list(fixtures())
        for i in range(1,15):c.reconcile(runs[:i])
        self.assertEqual(c.pss.matched(runs,'A','D')['half_gib'],[0.,0.])
        for i,key,val in [(0,'exit',1),(1,'logits','bad'),(3,'score',{'wrong':1}),(4,'arm','A'),(5,'start_ns',0),(8,'pid',1)]:
            bad=deepcopy(runs);bad[i][key]=val
            with self.assertRaises(RuntimeError):c.reconcile(bad)
        for i,key in [(1,'blobs'),(3,'route'),(7,'active'),(9,'blobs')]:
            bad=deepcopy(runs);bad[i]['ledger'][key]=0
            with self.assertRaises(RuntimeError):c.reconcile(bad)

    def test_pss(self):
        q=c.pss
        self.assertEqual(q.parse(b'Pss:    1234 kB\n'),1234*1024)
        for bad in (b'',b'Pss: 0 kB\n',b'Pss: 33 kB\n'*2,b'Pss: 1 MB\n'):
            with self.assertRaises(RuntimeError):q.parse(bad)
        r=next(fixtures())['memory']
        for k,val in [(0,0),(1,102),(2,0),(3,400*q.STRIDE),(4,123)]:
            bad=deepcopy(r);bad[0][k]=val
            with self.assertRaises(RuntimeError):q.bins(bad,0,100)
        for mode in ('low189','low198'):
            banner,err=mock(mode)
            with self.assertRaises(ValueError):c.receipt.parse(banner,err,mode,'stock',price=True)
            with self.assertRaises(ValueError):c.receipt.parse(banner,err,mode,'stock')

    def test_flags(self):
        x=c.cli.setup()
        for i,arm in enumerate(c.ORDER):
            folder=c.RUN/(str(i)+arm)
            args,env,exe=c.launch(folder,x,arm)
            self.assertEqual(args[-7:-1],['--expert-cache','2280','--diag-tier-frozen','--resident-budget-gib','57','--tokens'])
            self.assertEqual('LAB313_VICTIM' in env,arm in c.ARMS)
            self.assertEqual(exe==c.identity.STOCK,arm=='S')
            with self.assertRaises(RuntimeError):c.launch(folder,x,'X')

if __name__=='__main__':unittest.main()
