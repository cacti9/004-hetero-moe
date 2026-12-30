"""Pure synthetic CPU fixtures at the full vocabulary width."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from probes.ista_loss_framing.loss_framing import validate, VOCAB, STRIDE
from probes.ista_pilot_framing.test_framing import BLOCK, WARNING

PROMPT = (0, 70, 28)
BANNER = b'auto flags: resident 66.4 GB, pool-workers 15\n'
OUT = BANNER + b'R 0 1\nR 1 129279\nT 0\n'
ERR = (b'basalt generate: RAM floor 19.7 GiB of 78.0 GiB free\n' + BLOCK +
       b'basalt generate: sampling greedy\nbasalt generate: prompt 425 ms, 1 tokens in 0 ms\n')


def row(*peaks):
    data = bytearray(STRIDE)
    for col in peaks:
        struct.pack_into('<f',data,col*4,4.5)
    return bytes(data)


RAW = row(1,2) + row(VOCAB-1) + row(0)


class Framing(unittest.TestCase):
    def test_offsets_ties_and_eos(self):
        rows = validate(PROMPT,OUT,ERR,RAW)
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r.readonly and len(r)==129280 and r.nbytes==517120 for r in rows))
        self.assertEqual([r[i] for r,i in zip(rows,[1,129279,0])],[4.5]*3)
        validate(PROMPT,OUT.replace(b'T 0',b'T 1'),ERR,RAW[:2*STRIDE]+row(1))
        self.assertEqual(768*STRIDE,397148160)

    def test_hybrid(self):
        out=OUT.replace(b'66.4 GB',b'69.1 GB')
        err=ERR.replace(b'36.5 GiB',b'37.9 GiB').replace(b'61.9 GiB',b'64.3 GiB').replace(b'8.64 GiB',b'8.98 GiB')
        self.assertEqual(len(validate(PROMPT,out,err,RAW,l0_mx=True)),3)
        for a,b,option in ((out,err,False),(out,ERR,True),(OUT,err,True),(OUT,ERR,True),(out,err,1)):
            with self.assertRaises(ValueError): validate(PROMPT,a,b,RAW,l0_mx=option)

    def test_frozen_eos(self):
        self.assertEqual(len(validate((0,1,1),OUT,ERR,RAW,eos_indices=(1,2))),3)
        for wrong in ((),(1,),(2,1),(1,1,2),(True,2)):
            with self.assertRaises(ValueError): validate((0,1,1),OUT,ERR,RAW,eos_indices=wrong)

    def test_large_transcript(self):
        n = 96
        out = BANNER + b''.join(f'R {i} 129279\n'.encode() for i in range(n-1)) + b'T 129279\n'
        self.assertGreater(len(out),1024)
        self.assertEqual(len(validate(tuple([0]+[2]*(n-1)),out,ERR,row(129279)*n)),n)

    def test_bad_output(self):
        for old,new in [(b'R 0 1',b'R 0 2'), (b'R 1',b'R 0'), (b'R 1',b'R 01'),
                        (b'T 0',b'T 1'), (b'T 0',b'R 2 0'), (b'129279',b'129280'),
                        (b'T 0',b'T 0\nT 0'), (b'R 0 1',b'R 0 01'), (b'66.4',b'65.1')]:
            with self.subTest(new=new),self.assertRaises(ValueError):
                validate(PROMPT,OUT.replace(old,new),ERR,RAW)

    def test_diagnostics(self):
        for bad in [ERR.replace(WARNING,b''),ERR.replace(WARNING,WARNING*2),
                    ERR.replace(b'1 tokens',b'2 tokens'),ERR+b'basalt: warning: unexpected\n',
                    ERR+b'basalt generate: batched prefill 2 tokens in 12 ms\n',ERR+b'basalt: error: x\n']:
            with self.assertRaises(ValueError):
                validate(PROMPT,OUT,bad,RAW)

    def test_logits_and_prompt(self):
        for bad in [RAW[:-1],RAW+b'x',bytearray(RAW),RAW[STRIDE:]+RAW[:STRIDE],
                    *(RAW[:-4]+struct.pack('<f',x) for x in (float('inf'),-float('inf'),float('nan')))]:
            with self.assertRaises(ValueError):
                validate(PROMPT,OUT,ERR,bad)
        for prompt in [(0,), (0,True,3), (0,1,4), (0,-1,2), (0,2,VOCAB), (2,)*769]:
            with self.assertRaisesRegex(ValueError,'prompt'):
                validate(prompt,OUT,ERR,RAW)


if __name__=='__main__':
    unittest.main()
