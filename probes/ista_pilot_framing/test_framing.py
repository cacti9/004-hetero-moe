"""CPU-only invented bytes; no model IDs or engine calls."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'ista_quality_pilot')]
from framing import normalize
import pilot
from test_pilot import PINS, ROWS, NONCES, codec

HOMES = b'basalt deepseek41: expert homes of 384 per layer: main card 31, second card 0, RAM 222, file 131; main card copies 0 (21182 MiB free as the tier opened)\n'
WARNING = b'basalt: warning: 5240 experts on SSD (36.5 GiB) \xc2\xb7 free 36.5 GiB RAM, or --gpu 0,1 --gpu-mode peer\n'
VRAM = b'basalt deepseek41: VRAM expert tier 8.64 GiB, 31 of 384 experts per layer (8%); CPU pool 15 workers\n'
LOAD = b'basalt deepseek41: RAM expert tier 61.9 GiB (222 of 384 experts per layer) loaded in 24.1 s\n'
BLOCK = HOMES + WARNING + VRAM + b'basalt loader: synthetic\n' + LOAD


def streams(row):
    return (b'auto flags: resident 66.4 GB, pool-workers 15\n' + row.stdout.partition(b'\n')[2],
            row.stderr.replace(b'basalt generate: sampling',BLOCK + b'basalt generate: sampling'))


class Framing(unittest.TestCase):
    def test_original_rejection_and_complete_pairs(self):
        observations = []
        for row in ROWS:
            out,err = streams(row)
            with self.assertRaisesRegex(pilot.Invalid,'diagnostic'):
                pilot.parse(PINS,0,out,err)
            a,b = normalize(out,err)
            self.assertEqual((a,b),(out,err.replace(b': warning: ',b': ')))
            observations.append(replace(row,stdout=a,stderr=b))
        self.assertEqual(pilot.evaluate(PINS,codec,NONCES,tuple(observations)),
                         pilot.evaluate(PINS,codec,NONCES,ROWS))

    def test_other_capacity(self):
        out,err = streams(ROWS[0])
        for before,after in [(b'222',b'204'),(b'131',b'149'),(b'5240',b'5960'),
                             (b'36.5',b'41.5'),(b'61.9',b'56.8')]:
            err = err.replace(before,after)
        pilot.parse(PINS,0,*normalize(out.replace(b'66.4',b'61.0'),err))

    def test_alterations(self):
        out,err = streams(ROWS[0])
        for x,y in [(b'5240',b'5241'),(b'\xc2\xb7',b'.'),(b'36.5',b'36.6'),(b'file 131',b'file 132'),
                    (b'card 0,',b'card 1,'),(b'61.9',b'62.0'),(b'8%',b'9%'),(b'15 workers',b'14 workers'),
                    (WARNING,b''),(WARNING,WARNING*2),(WARNING,WARNING.rstrip()+b' extra\n'),
                    (HOMES,HOMES*2),(LOAD,b''),(WARNING+VRAM,VRAM+WARNING),
                    (b'basalt: warning:',b'basalt: error:')]:
            with self.subTest(change=x), self.assertRaises(ValueError):
                normalize(out,err.replace(x,y,1))
        for extra in [b'late: Error: x\n',b'\0\n',b'x'*(2**20)+b'\n',b'warning: other\n']:
            with self.assertRaises(ValueError):
                normalize(out,err+extra)

    def test_no_repair_of_generation(self):
        out,err = streams(ROWS[0])
        for a,b in [(out+b'T 1\n',err),(out,err+b'basalt generate: windows 3\n'),
                    (out.replace(b'T 2\n',b'T 1\n'),err),(out,err.replace(b'3 tokens in 82',b'4 tokens in 82'))]:
            with self.assertRaises(pilot.Invalid):
                pilot.parse(PINS,0,*normalize(a,b))


if __name__=='__main__':
    unittest.main()
