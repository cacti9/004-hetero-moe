"""Host-only contract tests, synthetic startup text, no engine or service access."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import contract18 as c

def fixture(p,n,r=141):
    base=(f'expert homes of 384 per layer: main card {p}, second card 0, RAM {r}, file {384-p-r}; main card copies 0\n'
          f'VRAM expert tier {n} of 384 experts per layer ({p} beside the prompt workspaces)\n'
          f'VRAM expert tier seed: {40*(n-p)} of {40*(n-p)} copy slots filled from the {r} experts a layer held in RAM\n')
    text=base+('BH loaded width=75 bytes=59719680000 ok\nBH writer slot=0 stripes=100 ok\nBH writer slot=1 stripes=100 ok\n'
          f'BH STQ v8 RAM allocated={64172851200 if r==141 else 63669534720} homes={r} spare=1 per layer\n'
          f'BH STQ v8 primary={p} copy_plan={n-p} cap=54\n')
    for l in range(40):
        text+=(f'BH parity L={l} slot={l%2} first={75*(l//2)} count=75\n'
               f'BH homes L={l} primary={p} ram={r} file={309-p-r} card=75 RAM_ranks={p}:54,130:{74+p+r}\n'
               f'BH seed L={l} primary={p} copies={n-p} filled={n} slots={n} bytes={9629184*n} capacity={11288064*n} conflicts=0\n')
    audit=text+''.join(f'BH occupancy step={step} gpu={n*40} slots={n*40} hot=3000 conflicts=0\n' for step in [0,123])
    return base,text,audit

class Tests(unittest.TestCase):
    def test_artifacts(self):
        for mode in c.PINS:
            exe,path,guard=c.artifacts(mode,offline=True);guard();self.assertEqual(c.sha(exe),c.PINS[mode]);self.assertEqual(path,c.s.dest)
            for ctx in [8192,262144]:
                opts=c.options(mode,ctx);self.assertEqual(opts[1::2],[str(ctx),'dynamic','direct','fp8','8192','2304','59.50','140','54'])
    def test_live_contract(self):
        import p150_stq as stq
        self.assertEqual(stq.PINS,c.PINS)
        self.assertEqual(stq.PACK,c.s.dest)
        for p in (13,14):
            stock,dual,audit=fixture(p,32,140)
            for mode,text in [(c.SOLO,stock),(c.DUAL,dual)]:
                self.assertEqual(stq.geometry(text,mode),c.geometry(text,mode,ram=140))
            self.assertEqual(c.geometry(audit,c.DUAL,audit=True,ram=140),(p,32,140))
            with self.assertRaises(RuntimeError):stq.geometry(audit,c.DUAL)
            for old,new in [('conflicts=0','conflicts=1'),('140','141'),('130:','129:'),('capacity=','capacity=-'),('cap=54','cap=55')]:
                self.assertIn(old,dual)
                with self.assertRaises(RuntimeError):stq.geometry(dual.replace(old,new,1),c.DUAL)
    def test_active_profiles(self):
        from unittest.mock import patch
        import p150_service as svc
        with patch.object(svc.binding,'resolve',side_effect=lambda ids:ids) as resolve:
            self.assertEqual(svc.select_cards(c.SOLO),());resolve.assert_not_called()
            self.assertEqual(svc.select_cards(c.DUAL),(svc.binding.A,svc.binding.B))
            resolve.assert_called_once_with((svc.binding.A,svc.binding.B))
        self.assertEqual(svc.bank_path(c.DUAL),c.BANK)
        with self.assertRaises(RuntimeError):svc.bank_path('speed2')
        for mode in c.PINS:
            self.assertEqual(svc.model_alias(mode),c.ALIAS)
            self.assertEqual(svc.memory_limits(mode),(80,82))
            for ctx in (8192,262144):
                self.assertEqual(svc.tier_args(mode,ctx),c.options(mode,ctx)[-4:])
            with self.assertRaisesRegex(RuntimeError,'STQ context'):svc.artifacts(mode,16384)
    def test_two_installed_profiles_offline(self):
        import p150_service as svc
        modes={c.SOLO,c.DUAL}
        self.assertEqual(set(svc.active_modes()),modes)
        for mode in modes:
            for context in (8192,262144):
                exe,pack,verify=svc.artifacts(mode,context)
                verify()
                root=svc.DEST
                self.assertEqual(pack,c.s.dest)
                if mode==c.DUAL:
                    root=svc.DEST/'phase22'
                    self.assertEqual(c.sha(exe),svc.stripe.PIN)
                    self.assertEqual(c.sha(svc.DEST/mode/'bin/basalt'),c.CANDIDATE)
                self.assertEqual(exe,root/mode/'bin/basalt')
                self.assertTrue(pack.is_file())
                if mode in svc.DUAL:self.assertEqual(svc.bank_path(mode),c.BANK)
    def test_seal(self):
        from unittest.mock import patch
        import tempfile, json, os, p150_stq as stq
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();pack=root/'fixture';seal=root/'seal';active=root/'active'
            pack.write_bytes(b'fake');pack.chmod(0o600)
            proof={'uuid':'test','files':[{'stamp':stq.stamp(pack),'name':'fixture','sha256':stq.DIGEST}]}
            seal.write_text(json.dumps(proof))
            with patch.multiple(stq,SEAL=seal,ACTIVE=active,PACK=pack,RECEIPT=c.sha(seal),SPEED='a'*64,LONG='b'*64),patch.object(stq.sp,'check_output',return_value='test'):
                active.write_bytes(stq.commit());watched={}
                with self.assertRaisesRegex(RuntimeError,'pack drift'):stq.watch(watched,'test')
                with self.assertRaisesRegex(RuntimeError,'filesystem'):stq.watch({},'wrong')
                active.write_bytes(b'unknown')
                with self.assertRaisesRegex(RuntimeError,'unknown STQ release'):stq.watch({},'test')
                with patch.object(stq,'LONG',None):
                    with self.assertRaisesRegex(RuntimeError,'not qualified'):stq.commit()
    def test_synthetic(self):
        for p,n in [(1,6),(16,32),(53,54)]:
            stock,dual,audit=fixture(p,n)
            for mode,text,dev in [(c.SOLO,stock,False),(c.DUAL,dual,False),(c.DUAL,audit,True)]:self.assertEqual(c.geometry(text,mode,audit=dev),(p,n,141))
            with self.assertRaises(RuntimeError):c.geometry(dual,c.SOLO)
            with self.assertRaises(RuntimeError):c.geometry(audit,c.DUAL)
            for old,new in [('hot=3000','hot=2999'),('130:','129:'),('step=123','step=0'),('cap=54','cap=55'),('slot=1 stripes','slot=0 stripes'),('conflicts=0','conflicts=1'),('capacity=','capacity=-'),('BH homes L=3 ','BH homes L=2 '),('RAM 141','RAM 140')]:
                self.assertIn(old,audit)
                with self.assertRaises(RuntimeError):c.geometry(audit.replace(old,new,1),c.DUAL,audit=True)
        with self.assertRaises(RuntimeError):c.geometry(fixture(45,55)[2],c.DUAL,audit=True)
if __name__=='__main__':unittest.main()
