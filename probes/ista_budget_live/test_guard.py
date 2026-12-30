"""Parser and telemetry tests only, no hardware/engine/service or model."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import ista_budget_guard as g


class TestGuard(unittest.TestCase):
    def setUp(self):
        self.a=g.config.plan('a1')
        self.b=g.config.plan('b1')
        self.text=next((g.LAB/'.scratch/T099/on/.cache/basalt').glob('*/engine.log')).read_text()

    def test_tiers(self):
        self.assertEqual(g.placements(self.text,self.a),dict(primary=31,ram=222,file=131,slots=55,exact_t181=True))
        load_only=next((g.ROOT/'load-only-02/a1/.cache/basalt').glob('*/engine.log')).read_text()
        self.assertEqual(g.placements(load_only,self.a),dict(primary=30,ram=217,file=137,slots=54,exact_t181=False))
        with self.assertRaises(RuntimeError): g.placements(load_only.replace('30 beside','31 beside'),self.a)
        with self.assertRaises(RuntimeError): g.placements(self.text,self.b)
        b=self.text.replace('RAM 222, file 131','RAM 204, file 149').replace('222 of 384','204 of 384').replace('222 experts a layer','204 experts a layer')
        self.assertEqual(g.placements(b,self.b)['ram'],204)
        for phrase in ('CPU pool 15','main card 31','drafter on GPU 0','second card 0','960 of 960','RAM 222','file 131','55 of 384'):
            with self.assertRaises(RuntimeError): g.placements(self.text.replace(phrase,'invalid'),self.a)
        with self.assertRaises(RuntimeError): g.placements(self.text*2,self.a)

    def test_metrics(self):
        tier=g.placements(self.text,self.a)
        m='basalt_ram_experts_bytes{model_name="basalt"} 66710405120\nbasalt_resident_budget_requested_bytes{model_name="basalt"} 66571993088\n'
        g.budget_metrics(m,self.a,tier)
        for wrong in ('',m*2,m.replace('088','089'),m.replace('120','121')):
            with self.assertRaises(RuntimeError): g.budget_metrics(wrong,self.a,tier)

    def test_registration(self):
        from unittest.mock import patch
        with patch.object(g.http.client,'HTTPConnection') as factory:
            con=factory.return_value
            response=con.getresponse.return_value
            response.status=503
            response.read.return_value=b'{"service":"basalt","status":"starting"}'
            self.assertEqual(json.loads(g.web('/health'))['status'],'starting')
            with self.assertRaises(RuntimeError): g.web('/metrics?format=prometheus')
            response.read.return_value=b'{"service":"basalt","status":"failed"}'
            with self.assertRaises(RuntimeError): g.web('/health')
            response.status=200
            response.read.return_value=b'sample 1'
            self.assertEqual(g.web('/metrics?format=prometheus'),'sample 1')
            con.request.assert_called_with('GET','/metrics?format=prometheus')

    def test_workload(self):
        with tempfile.TemporaryDirectory(dir=g.ROOT) as tmp:
            path=Path(tmp)
            fake={'kind':'stream','ok':True,'finish_reason':'length','request':{'temperature':0,'chat_template_kwargs':{'enable_thinking':False}},
                  'usage':{'completion_tokens':2048,'completion_tokens_details':{'reasoning_tokens':0}},
                  'server_timings':{'predicted_n':2048,'cache_n':0,'prompt_n':112,'draft_n_accepted':1200,'draft_n':1400,'decode_window_tokens':2048,'decode_windows':620},
                  'ttft_s':4,'e2e_s':42}
            (path/'second.sha256').write_text('a'*64+' 1400\n')
            def verify():
                (path/'second.jsonl').write_text(json.dumps(fake)+'\n')
                return g.result(path,'second',2048)
            self.assertEqual(verify()['ttft'],4)
            for key in ('cache_n','prompt_n','decode_window_tokens','predicted_n','draft_n_accepted'):
                old=fake['server_timings'][key]
                fake['server_timings'][key]=0 if old else 1
                with self.assertRaises(RuntimeError): verify()
                fake['server_timings'][key]=old
            fake['request']['temperature']=1
            with self.assertRaises(RuntimeError): verify()


if __name__=='__main__': unittest.main()
