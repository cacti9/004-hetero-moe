"""Phase 21A. No resolution against real sysfs, card opens, GPU or services."""
import contextlib
import io
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import p150_service as svc
import p150_canary as c


def card(serial, idx, bridge, pci):
    return c.binding.Binding(serial,Path('/fake/sys'),Path(f'/dev/tenstorrent/{idx}'),
                             Path('/fake')/bridge/pci,idx,42,43)
A=card(c.binding.A,1,'0000:48:00.0','0000:49:00.0')
B=card(c.binding.B,0,'0000:18:00.0','0000:19:00.0')


def transcript(b):
    return '\n'.join('stage='+s for s in c.STAGES)+'\n'+b.log_line(0)+f'''
GRID id=0 usable=120 selected=120 harvested=0x781 rows_off=0x3
DMA id=0 mapped_kib=1024 mode=KMD_NOC_DMA
  [NoC coords] ncrisc=120/120 | mcast=2 rects
MOE id=0 dma=1 seq=1 cmd_bytes=128 in_bytes=10240 out_bytes=10240
MOE id=0 input_matched_prefix=10240/10240
PASS serial={b.serial} channels=8 words=256 lanes=5120 rel_L2=0.003
BH parked all opened cards
'''

class Tests(unittest.TestCase):
    def test_bar_pattern(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'mock'
            sp.run(['g++','-std=c++20','-Wall','-Wextra','-Werror',Path(__file__).with_name('test_bar21.cpp'),'-o',exe],check=True)
            sp.run([exe],check=True,timeout=5)

    def test_offline_elf(self):
        self.assertEqual(c.sha(c.EXE),c.PIN)
        r=sp.run([c.EXE,'--cpu-test'],capture_output=True,text=True,check=True,timeout=8)
        self.assertIn('PASS CPU quarter',r.stdout)
        self.assertEqual(r.stderr.count('park called after failure'),6)

    def test_strict_transcript(self):
        for b in (A,B):
            text=transcript(b)
            self.assertEqual(c.validate(b,0,text),'0.003')
            for old,new in [('stage=BAR4',''),('dma=1','dma=0'),('ncrisc=120','ncrisc=119'),
                            ('0.003','nan'),('0.003','0.02'),('channels=8','channels=7'),
                            ('usable=120','usable=121'),('BH parked',''),('seq=1','seq=2'),
                            ('input_matched_prefix=10240','input_matched_prefix=8'),(b.serial,'other')]:
                with self.assertRaises(RuntimeError):c.validate(b,0,text.replace(old,new))
            with self.assertRaises(RuntimeError):c.validate(b,1,text)
            with self.assertRaises(RuntimeError):c.validate(b,0,text+text)

    def test_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            files=tuple(Path(tmp)/n for n in ('one','two'))
            for p in files:p.touch(mode=0o600)
            with patch.object(c,'LOCKS',files):
                with c.exclusive() as fds:
                    self.assertEqual(len(fds),2)
                    with self.assertRaises(BlockingIOError),c.exclusive():pass
                with c.exclusive():pass
                files[1].unlink()
                with self.assertRaises(FileNotFoundError),c.exclusive():pass

    def test_child_arguments(self):
        for b in (A,B):
            with patch.object(c.sp,'run',return_value=sp.CompletedProcess([],0,transcript(b))) as child:
                c.one(b,(8,9))
                args,kwargs=child.call_args
                self.assertEqual(args[0], [c.EXE,'--locked','8','9',b.node,b.pci.name])
                self.assertEqual(kwargs['pass_fds'],(8,9))
                self.assertEqual(kwargs['env'],{'LANG':'C','BASALT_BH_SERIALS':b.serial,'BH_DIAG':'1'})
        with patch.object(c,'PIN','wrong'),patch.object(c.sp,'run') as child:
            with self.assertRaisesRegex(RuntimeError,'binary drift'):c.one(A,(8,9))
            child.assert_not_called()

    def test_error_diagnosis(self):
        for reason in ('FAIL stage=BAR4: mismatch channel=2','FAIL stage=DMA: 0xbad10002','FAIL stage=answer: KAT lane=752 actual=inf'):
            mock=Mock(STOP=False,GIB=2**30)
            mock.shutil.disk_usage.return_value.free=100*mock.GIB
            with patch.object(c.binding,'verify'),patch.object(c.binding.Binding,'heartbeat',return_value=5), \
                 patch.object(c.sp,'run',return_value=sp.CompletedProcess([],1,reason)) as child:
                with self.assertRaises(RuntimeError) as error:c.run(mock,(B,),(8,9))
                for field in ('card=B',B.serial,str(B.node),'0000:19:00.0/remove','0000:18:00.0/rescan',reason):
                    self.assertIn(field,str(error.exception))
                self.assertEqual(child.call_count,1)  # no recovery commands or retries

    def test_pair(self):
        mock=Mock(STOP=False,GIB=2**30)
        mock.shutil.disk_usage.return_value.free=100*mock.GIB
        mock.read.return_value='800'
        with patch.object(c.binding,'verify'),patch.object(c.binding.Binding,'heartbeat',side_effect=[1,2,3,3,4,4]), \
             patch.object(c,'one',return_value='0.003') as one,contextlib.redirect_stdout(io.StringIO()) as text:
            c.run(mock,(A,B),(8,9))
            self.assertEqual([args.args[0] for args in one.call_args_list],[A,B])
            self.assertEqual(mock.card_health.call_count,6)
            self.assertIn('BH parked all opened cards',text.getvalue())
            with self.assertRaises(RuntimeError):c.run(mock,(B,A),(8,9))

    def test_auto_preflight(self):
        for mode in svc.active_modes():
            for skip in (False,True):
                cards=(A,B) if mode in svc.DUAL else ()
                opts=SimpleNamespace(mode=mode,skip_canary=skip)
                with patch.object(svc,'CANARY_RELEASED',True),patch.object(c,'run') as run, \
                     patch.object(svc,'health') as health,contextlib.redirect_stdout(io.StringIO()):
                    svc.active_check(opts,cards,(8,9))
                    if cards and not skip:
                        run.assert_called_once_with(svc,cards,(8,9))
                        health.assert_called_once_with(mode,pre=True,cards=cards)
                    else:run.assert_not_called()

    def test_check_cli(self):
        for mode in svc.active_modes():
            for ctx in (8192,262144):
                cards=(A,B) if mode in svc.DUAL else ()
                with patch.multiple(svc,CANARY_RELEASED=True,asr_status=Mock(),check_port=Mock(),
                                    select_cards=Mock(return_value=cards),health=Mock(),launch=Mock()), \
                        patch.object(c,'exclusive',return_value=contextlib.nullcontext((8,9))) as lock, \
                        patch.object(c,'run') as check,patch.object(svc.signal,'signal'),patch.object(svc.os,'umask'), \
                        patch.object(sys,'argv',['serve_p150.sh','--mode',mode,'--max-context',str(ctx),'--check']), \
                        contextlib.redirect_stdout(io.StringIO()):
                    svc.main()
                    self.assertEqual(check.call_count,int(bool(cards)))
                    self.assertEqual(lock.call_count,int(bool(cards)))
                    svc.launch.assert_not_called()
                    svc.health.assert_called_with(mode,pre=True,cards=cards)

    def test_veto_before_basalt(self):
        opts=SimpleNamespace(mode=svc.stq.DUAL,inside=Path.cwd(),max_context=8192,port=1234,skip_canary=False)
        with patch.multiple(svc,CANARY_RELEASED=True,RUNS=Path.cwd().parent,read=Mock(return_value='0::/test'),
                            guard_limits=Mock(),health=Mock(),select_cards=Mock(return_value=(A,B)),
                            artifacts=Mock(return_value=(None,None,None)),check_port=Mock()), \
                patch.object(c,'run',side_effect=RuntimeError('DMA veto')),patch.object(svc.sp,'Popen') as launch:
            with self.assertRaisesRegex(RuntimeError,'DMA veto'):svc.serve_locked(opts,(8,9))
            launch.assert_not_called()

if __name__=='__main__':unittest.main()
