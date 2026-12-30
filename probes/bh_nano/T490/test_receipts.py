import sys
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight
import receipts


class Fake:
    def __init__(self, serial):
        self.serial = serial

    def log_line(self, i):
        return f'BH bound slot={i} serial={self.serial}'


class Tests(unittest.TestCase):
    def test_locks(self):
        with TemporaryDirectory() as root:
            a, b = [Path(root)/p for p in 'ab']
            with a.open('xb') as f, b.open('xb') as g:
                fds = f.fileno(), g.fileno()
                preflight.inherited(fds, (a, b))
                with self.assertRaises(RuntimeError):
                    preflight.inherited(fds, (b, a))
                with self.assertRaises(RuntimeError):
                    preflight.inherited(fds * 2, (a, b))

    def test_mock_canary_failure_blocks(self):
        with patch.object(preflight, 'inherited'), patch.object(preflight.signal, 'signal'), \
             patch.object(preflight.binding, 'resolve', return_value=('A','B')), \
             patch.object(preflight.canary, 'run', side_effect=RuntimeError('KAT')) as run, \
             patch.object(preflight.binding, 'verify') as post:
            with self.assertRaisesRegex(RuntimeError, 'KAT'):
                preflight.main(['--locked','3','4'])
            run.assert_called_once()
            post.assert_not_called()

    def test_kat(self):
        b=Fake('X')
        out='PASS nano serial=X ordinal=26 workers=120 slot=7167 T=1,2,4,8,17,32,8,8 stress=disjoint80,mixed44 lanes=61440\nBH parked all opened cards\n'
        err=b.log_line(0)+'\n'
        for n,tag in zip([1,2,4,8,17,32,8,8],['']*6+[' disjoint80',' mixed44']):
            err+=f'run ordinal=26 T={n}{tag}\nT={n} lanes={n*768} worst_row_rel_L2=0.001 peak_over_rms=0.01\n'
        receipts.kat(0,out,err,0,b)
        for bad in ['nan','inf','-0.1','0.031']:
            with self.assertRaises(ValueError):
                receipts.kat(0,out,err.replace('0.001',bad,1),0,b)
        with self.assertRaises(ValueError):
            receipts.kat(0,out,err.replace('disjoint80','mixed44'),0,b)

    def test_engine(self):
        cards = [Fake('X'),Fake('Y')]
        pins = ['test1','test2']
        text = 'Canary card=A serial=X ok\nCanary card=B serial=Y ok\nBH parked all opened cards; canary elapsed=1.0s\n'
        for c in (0,1):
            text += cards[c].log_line(c)+f'\nNANO loaded slot={c} experts=7168 sha256={pins[c]}\n'
        for c in (1,0):
            text+=f'NANO closed slot={c} calls=14 rows=28\n'
        for l in range(28):
            text+=f'NANO ordinal={l} calls_by_width=0,1'+',0'*30+'\n'
        text+='NANO park=clean\n'
        self.assertEqual(receipts.dual(0,text,cards,pins)[1],1)
        for status,trial in [(1,text),(0,text+'fatal'),(0,text+'NANO park=clean\n')]+[(0,text.replace(s,'',1)) for s in ('NANO park=clean','closed slot=1','serial=X','test2','ordinal=4','0,1,0','canary elapsed=')]:
            with self.assertRaises(ValueError):
                receipts.dual(status,trial,cards,pins)


if __name__=='__main__':
    unittest.main()
