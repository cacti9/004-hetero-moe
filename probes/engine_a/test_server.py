"""CPU fixtures only: authenticate and replay framing, detect corruption, test seal and postflight."""
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(LAB/'scripts'))
import engine_a_guard as a
import serial_envelope as e
from client import bench
from suite import payload, sha


class Test(unittest.TestCase):
    def setUp(self):
        self.plan=a.frozen()
        r=next(json.loads(s) for s in (LAB/'.scratch/T186/a1/first.jsonl').read_text().splitlines() if json.loads(s)['kind']=='stream')
        self.case=self.plan['rows']['S0']
        r.update(request=payload(self.case),case='S0',text='test',text_sha=sha(b'test'))
        self.r=r

    def test_client(self):
        self.assertEqual(a.client.validate(self.case,self.r)['tokens'],512)
        for key,value in [('finish_reason','stop'),('case','C10'),('response_model','not-basalt'),('text','drift'),('done_ns',1),('ok',False)]:
            with self.assertRaises(ValueError):
                a.client.validate(self.case,dict(self.r,**{key:value}))
        for group,k,v in [('request','seed',0),('server_timings','draft_n',0),('server_timings','cache_n',1),('usage','total_tokens',0)]:
            r=copy.deepcopy(self.r); r[group][k]=v
            with self.assertRaises(ValueError): a.client.validate(self.case,r)

    def test_wire(self):
        # Exercise real T043 stream parser incl. zero-content role chunk, terminal usage and [DONE].
        r=self.r
        def event(content,finish=None):
            row=dict(id='mock',object='chat.completion.chunk',model='basalt',choices=[dict(index=0,delta={'content':content},finish_reason=finish)])
            if finish: row['timings']=dict(r['server_timings'],prompt_ms=.01,predicted_ms=.01)
            return 'data: '+json.dumps(row)+'\n\n'
        raw=event('')+event('demo')+event('','length')+'data: '+json.dumps(dict(id='mock',object='chat.completion.chunk',model='basalt',choices=[],usage=r['usage']))+'\n\ndata: [DONE]\n\n'
        class Response(io.BytesIO):
            status=200
            def getheader(self,*args): return 'text/event-stream'
        with tempfile.TemporaryDirectory(dir=LAB/'.scratch') as tmp, patch.object(bench,'sse',bench.sse), patch.object(bench,'payload',bench.payload),patch.object(bench.http.client,'HTTPConnection') as con:
            old=Path.cwd(); os.chdir(tmp)
            try:
                Path('auth').write_text('z'*64)
                con.return_value.getresponse.return_value=Response(raw.encode())
                a.client.main('dev',0)
                self.assertEqual(json.loads(Path('000.json').read_bytes())['text'],'demo')
                self.assertIn('Authorization',con.return_value.request.call_args.kwargs['headers'])
                Path('000.json').unlink()
                con.return_value.getresponse.return_value=Response(raw.split('[DONE]')[0].encode())
                with self.assertRaises(ValueError): a.client.main('dev',0)
                self.assertFalse(Path('000.json').exists())
            finally: os.chdir(old)

    def test_geometry(self):
        text=next((LAB/'.scratch/T050/ista1').glob('.cache/basalt/*/engine.log')).read_text()
        self.assertEqual(a.g.placements(text,a.flags())['ram'],213)
        with self.assertRaises(RuntimeError): a.g.placements(text.replace('RAM 213','RAM 212'),a.flags())
        with self.assertRaises(RuntimeError): a.g.placements(text.replace('15 workers','14 workers'),a.flags())

    def test_growth(self):
        text=next((LAB/'.scratch/T050/ista1').glob('.cache/basalt/*/engine.log')).read_text()
        line=next(x for x in text.splitlines() if 'beside the prompt workspaces' in x)
        tier,h=a.placement_history(text+'\n'+line)
        self.assertEqual([v['after'] for v in h],[0,2])
        self.assertEqual(tier['slots'],h[-1]['slots'])
        for bad in [line.replace('56 of','63 of'),line.replace('31 beside','30 beside'),line+' warning']:
            with self.assertRaises(RuntimeError): a.placement_history(text+'\n'+bad)
        with self.assertRaises(RuntimeError): a.placement_history(text.replace(line,line+'\n'+line))

    def test_abba(self):
        import engine_a_treatment as t
        self.assertEqual([a.pack_of(367,i) for i in range(4)],[a.g.config.PACK,t.PATH,t.PATH,a.g.config.PACK])
        self.assertEqual([j for j,(x,y) in enumerate(zip(a.argv_for(LAB,a.g.config.PACK),a.argv_for(LAB,t.PATH),strict=True)) if x!=y],[2])
        baseline=json.loads((LAB/'.scratch/T365/live/complete.json').read_bytes())['starts']
        left,right=baseline
        starts=[left,copy.deepcopy(left),copy.deepcopy(right),right]
        result=t.judge(starts,a.grade)
        self.assertTrue(result['repeat_pass'] and result['paired_placement'])
        self.assertEqual(result['decision'],'inconclusive')
        for i in (1,2):
            cand=starts[i]
            cand['scores']=dict.fromkeys(cand['scores'],True)
        self.assertEqual(t.judge(starts,a.grade)['decision'],'adopt')
        starts[2]['service']['snapshots']['S2']['pss']+=3*2**30
        self.assertEqual(t.judge(starts,a.grade)['decision'],'reject')
        starts[2]['log']['attachments'][-1]['slots']-=1
        self.assertEqual(t.judge(starts,a.grade)['decision'],'inconclusive')

    def test_pressure(self):
        with tempfile.TemporaryDirectory(dir=LAB/'.scratch') as tmp,patch.object(e,'SERVE',365),patch.object(e,'LOG',Path(tmp)/'live.log'):
            row=dict(events=dict.fromkeys(['max','oom','oom_kill','oom_group_kill'],0),swap=0,peak=1)
            samples=[dict(sample=s,**row) for s in ['pre','serial','post','pre','serial','post','final']]
            def write(rows): e.LOG.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            write(samples); self.assertEqual(e.pressure()['samples'],7)
            for wrong in (samples[:-1],samples*2,[*samples[:-1],dict(samples[-1],swap=2)]):
                write(wrong)
                with self.assertRaises(RuntimeError): e.pressure()


if __name__=='__main__': unittest.main()
